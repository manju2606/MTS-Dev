"""Agentic paper-trading service: persists every decision and simulated fill, transactionally.

Paper-only. This module imports no broker client. Quotes and bars are passed in by callers
(scanner or scheduler) that have already validated them. Missing data never becomes a fill.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper.config import AgentConfig
from app.domain.services.agentic_paper.execution import (
    FillStatus,
    Quote,
    assert_paper_mode,
    simulate_btst_open_fill,
    simulate_market_fill,
)
from app.domain.services.agentic_paper.exits import (
    Bar,
    ExitKind,
    PositionLevels,
    breakeven_stop,
    next_exit_action,
)
from app.domain.services.agentic_paper.fees import compute_charges
from app.domain.services.agentic_paper.ledger import Ledger, LedgerEntry, reconcile
from app.domain.services.agentic_paper.risk import (
    EntryRequest,
    OpenPosition,
    PortfolioState,
    evaluate_entry,
)
from app.domain.services.agentic_paper.sizing import size_position
from app.infra.db.agentic_paper_models import (
    AgentActivityLogORM,
    AIPredictionORM,
    PaperOrderORM,
    PaperPortfolioORM,
    PaperPositionORM,
    PaperTradeORM,
    PaperTransactionORM,
    RiskEventORM,
)
from app.services.agentic_trade_alerts import alert_exit, alert_fill, alert_lockout

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
D = Decimal
CFG = AgentConfig()
LOCKOUT_CODES = {
    "DAILY_LOSS_LOCKOUT",
    "WEEKLY_LOSS_LOCKOUT",
    "CONSECUTIVE_LOSSES",
    "DRAWDOWN_LOCKOUT",
    "EMERGENCY_STOP",
}
PORTFOLIO_NAME = "Agentic Paper"


@dataclass(frozen=True)
class Candidate:
    symbol: str
    sector: str
    side: str  # BUY | SELL
    product: str  # MIS | CNC
    strategy: str  # INTRADAY | BTST | SWING
    entry: Decimal
    stop_loss: Decimal
    target1: Decimal
    target2: Decimal
    quote: Quote
    idempotency_key: str
    prediction_id: uuid.UUID | None = None
    model_version: str | None = None
    order_type: str = "MARKET"  # MARKET | BTST_OPEN
    reference_close: Decimal | None = None  # BTST: prior close used for gap checks
    open_price: Decimal | None = None  # BTST: next-session open
    entry_low: Decimal | None = None
    entry_high: Decimal | None = None


def _now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def _today_start() -> datetime:
    now = datetime.now(IST)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).replace(tzinfo=None)


async def log_activity(
    db: AsyncSession, agent: str, action: str, symbol: str | None = None, detail: dict | None = None
) -> None:
    db.add(
        AgentActivityLogORM(
            agent=agent, action=action, symbol=symbol, detail=detail, created_at=_now()
        )
    )


async def _risk_event(
    db: AsyncSession, p: PaperPortfolioORM, code: str, message: str, symbol: str | None
) -> None:
    db.add(
        RiskEventORM(
            portfolio_id=p.id, symbol=symbol, code=code, message=message, created_at=_now()
        )
    )


async def get_or_create_portfolio(db: AsyncSession) -> PaperPortfolioORM:
    row = (
        (await db.execute(select(PaperPortfolioORM).order_by(PaperPortfolioORM.created_at)))
        .scalars()
        .first()
    )
    if row is not None:
        return row
    cap = CFG.limits.starting_capital
    now = _now()
    p = PaperPortfolioORM(
        id=uuid.uuid4(),
        name=PORTFOLIO_NAME,
        starting_capital=cap,
        cash=cap,
        peak_equity=cap,
        paused=False,
        emergency_stop=False,
        created_at=now,
        updated_at=now,
    )
    db.add(p)
    db.add(
        PaperTransactionORM(
            portfolio_id=p.id,
            kind="CAPITAL",
            symbol=None,
            quantity=0,
            cash_delta=cap,
            ref="initial-capital",
            created_at=now,
        )
    )
    await log_activity(db, "execution", "PORTFOLIO_CREATED", detail={"capital": str(cap)})
    await db.flush()
    return p


async def open_positions(db: AsyncSession, p: PaperPortfolioORM) -> list[PaperPositionORM]:
    rows = await db.execute(
        select(PaperPositionORM)
        .where(PaperPositionORM.portfolio_id == p.id, PaperPositionORM.is_open.is_(True))
        .order_by(PaperPositionORM.opened_at)
    )
    return list(rows.scalars().all())


async def _realized_since(db: AsyncSession, p: PaperPortfolioORM, since: datetime) -> Decimal:
    val = await db.scalar(
        select(func.coalesce(func.sum(PaperTradeORM.net_pnl), 0)).where(
            PaperTradeORM.portfolio_id == p.id, PaperTradeORM.closed_at >= since
        )
    )
    return D(str(val or 0))


async def _consecutive_losses(db: AsyncSession, p: PaperPortfolioORM) -> int:
    """Losing trades in a row, counting only trades closed today: the streak resets each day."""
    rows = await db.execute(
        select(PaperTradeORM.net_pnl)
        .where(
            PaperTradeORM.portfolio_id == p.id,
            PaperTradeORM.closed_at >= _today_start(),
        )
        .order_by(PaperTradeORM.closed_at.desc())
        .limit(10)
    )
    count = 0
    for (pnl,) in rows.all():
        if D(str(pnl)) < 0:
            count += 1
        else:
            break
    return count


async def build_state(
    db: AsyncSession, p: PaperPortfolioORM, *, data_ok: bool, quote_age_seconds: float | None
) -> PortfolioState:
    opens = await open_positions(db, p)
    invested = sum((D(str(pos.invested)) for pos in opens), D("0"))
    cash = D(str(p.cash))
    equity = cash + invested
    peak = max(D(str(p.peak_equity)), equity)
    week_start = _today_start() - timedelta(days=_today_start().weekday())
    seen = await db.execute(
        select(PaperOrderORM.idempotency_key).where(PaperOrderORM.portfolio_id == p.id)
    )
    return PortfolioState(
        cash=cash,
        open_positions=tuple(
            OpenPosition(pos.symbol, pos.sector, D(str(pos.invested))) for pos in opens
        ),
        daily_realized_pnl=await _realized_since(db, p, _today_start()),
        weekly_realized_pnl=await _realized_since(db, p, week_start),
        consecutive_losses=await _consecutive_losses(db, p),
        peak_equity=peak,
        current_equity=equity,
        paused=p.paused,
        emergency_stop=p.emergency_stop,
        data_ok=data_ok,
        quote_age_seconds=quote_age_seconds,
        seen_idempotency_keys=frozenset(k for (k,) in seen.all()),
    )


async def _ledger_append(
    db: AsyncSession,
    p: PaperPortfolioORM,
    kind: str,
    symbol: str | None,
    qty: int,
    delta: Decimal,
    ref: str,
) -> None:
    db.add(
        PaperTransactionORM(
            portfolio_id=p.id,
            kind=kind,
            symbol=symbol,
            quantity=qty,
            cash_delta=delta,
            ref=ref,
            created_at=_now(),
        )
    )
    p.cash = D(str(p.cash)) + delta
    p.updated_at = _now()


async def place_entry(
    db: AsyncSession, p: PaperPortfolioORM, c: Candidate, *, cfg: AgentConfig = CFG
) -> dict:
    """Run one candidate through sizing, the Risk Agent, and simulated execution. All-or-nothing."""
    assert_paper_mode(cfg)
    state = await build_state(db, p, data_ok=True, quote_age_seconds=c.quote.age_seconds)

    per_share_risk = abs(c.entry - c.stop_loss)
    sized = size_position(
        entry=c.entry,
        stop_loss=c.stop_loss,
        max_planned_risk=cfg.limits.max_planned_risk,
        available_exposure=cfg.limits.max_exposure
        - sum((pos.invested for pos in state.open_positions), D("0")),
    )
    quantity = sized.quantity
    reasons: list[str] = []
    fill = None

    if quantity == 0:
        reasons.append(f"SIZING: {sized.reason}")
    else:
        verdict = evaluate_entry(
            EntryRequest(
                symbol=c.symbol,
                sector=c.sector,
                side=c.side,
                quantity=quantity,
                entry=c.entry,
                stop_loss=c.stop_loss,
                target1=c.target1,
                planned_risk=sized.risk_amount,
                investment=sized.investment,
                idempotency_key=c.idempotency_key,
            ),
            state,
            cfg.limits,
            min_risk_reward=cfg.min_risk_reward,
        )
        reasons.extend(verdict.reasons)
        for r in verdict.reasons:
            code = r.split(":", 1)[0]
            if code in LOCKOUT_CODES:
                await alert_lockout(db, code=code, message=r)

    if not reasons:
        if c.order_type == "BTST_OPEN":
            fill = simulate_btst_open_fill(
                side=c.side,
                quantity=quantity,
                reference_close=c.reference_close or D("0"),
                open_price=c.open_price,
                entry_low=c.entry_low or c.entry,
                entry_high=c.entry_high or c.entry,
                config=cfg,
            )
        else:
            fill = simulate_market_fill(side=c.side, quantity=quantity, quote=c.quote, config=cfg)
        if fill.status in (FillStatus.REJECTED, FillStatus.PENDING):
            reasons.append(f"EXECUTION: {fill.reason}")

    order_id = uuid.uuid4()
    now = _now()
    if reasons or fill is None or fill.status not in (FillStatus.FILLED, FillStatus.PARTIAL):
        status = "REJECTED"
        duplicate = c.idempotency_key in state.seen_idempotency_keys
        # A duplicate must not create a second order row: the key is already unique per portfolio.
        if not duplicate:
            db.add(
                PaperOrderORM(
                    id=order_id,
                    portfolio_id=p.id,
                    prediction_id=c.prediction_id,
                    idempotency_key=c.idempotency_key,
                    symbol=c.symbol,
                    sector=c.sector,
                    side=c.side,
                    product=c.product,
                    order_type=c.order_type,
                    strategy=c.strategy,
                    model_version=c.model_version,
                    requested_quantity=quantity,
                    filled_quantity=0,
                    requested_price=c.entry,
                    executed_price=None,
                    fees=D("0"),
                    status=status,
                    reason="; ".join(reasons) or "not filled",
                    created_at=now,
                )
            )
        for r in reasons:
            await _risk_event(db, p, r.split(":", 1)[0], r, c.symbol)
        await log_activity(
            db, "risk", "ORDER_REJECTED", c.symbol, {"reasons": reasons, "strategy": c.strategy}
        )
        await db.flush()
        return {"status": status, "order_id": str(order_id), "reasons": reasons}

    qty = fill.quantity
    price = fill.price or c.entry
    charges = compute_charges(
        side=c.side, product=c.product, quantity=qty, price=price, schedule=cfg.fees
    )
    fees = charges.total
    cash_delta = -(price * qty) - fees if c.side == "BUY" else (price * qty) - fees
    status = "FILLED" if fill.status == FillStatus.FILLED else "PARTIAL"

    db.add(
        PaperOrderORM(
            id=order_id,
            portfolio_id=p.id,
            prediction_id=c.prediction_id,
            idempotency_key=c.idempotency_key,
            symbol=c.symbol,
            sector=c.sector,
            side=c.side,
            product=c.product,
            order_type=c.order_type,
            strategy=c.strategy,
            model_version=c.model_version,
            requested_quantity=quantity,
            filled_quantity=qty,
            requested_price=c.entry,
            executed_price=price,
            fees=fees,
            status=status,
            reason=None,
            created_at=now,
        )
    )
    await _ledger_append(db, p, c.side, c.symbol, qty, cash_delta, f"order:{order_id}")
    position = PaperPositionORM(
        id=uuid.uuid4(),
        portfolio_id=p.id,
        entry_order_id=order_id,
        symbol=c.symbol,
        sector=c.sector,
        side=c.side,
        product=c.product,
        strategy=c.strategy,
        quantity=qty,
        original_quantity=qty,
        avg_entry=price,
        stop_loss=c.stop_loss,
        target1=c.target1,
        target2=c.target2,
        target1_hit=False,
        invested=price * qty,
        realized_pnl=D("0"),
        is_open=True,
        opened_at=now,
    )
    db.add(position)
    equity = D(str(p.cash)) + sum((pos.invested for pos in await open_positions(db, p)), D("0"))
    if equity > D(str(p.peak_equity)):
        p.peak_equity = equity
    await log_activity(
        db,
        "execution",
        "ORDER_FILLED",
        c.symbol,
        {
            "order_id": str(order_id),
            "side": c.side,
            "qty": qty,
            "price": str(price),
            "fees": str(fees),
        },
    )
    await alert_fill(
        db,
        order_id=order_id,
        symbol=c.symbol,
        side=c.side,
        strategy=c.strategy,
        quantity=qty,
        price=price,
        fees=fees,
        stop=c.stop_loss,
        target1=c.target1,
        target2=c.target2,
        capital_remaining=D(str(p.cash)),
        investment=price * qty,
        risk=per_share_risk * qty,
        score=None,
    )
    await db.flush()
    return {
        "status": status,
        "order_id": str(order_id),
        "position_id": str(position.id),
        "quantity": qty,
        "price": str(price),
        "fees": str(fees),
        "risk": str(per_share_risk * qty),
    }


async def process_exits(
    db: AsyncSession, p: PaperPortfolioORM, bars: dict[str, Bar], *, cfg: AgentConfig = CFG
) -> list[dict]:
    """Apply stop and target rules to each open position that has a bar. Skips missing bars."""
    assert_paper_mode(cfg)
    results: list[dict] = []
    for pos in await open_positions(db, p):
        bar = bars.get(pos.symbol)
        if bar is None:
            continue
        levels = PositionLevels(
            side=pos.side,
            entry=D(str(pos.avg_entry)),
            stop=D(str(pos.stop_loss)),
            target1=D(str(pos.target1)),
            target2=D(str(pos.target2)),
            target1_hit=pos.target1_hit,
        )
        action = next_exit_action(levels, bar, cfg)
        if action is None:
            continue
        results.append(await _close_part(db, p, pos, action, cfg))
    await db.flush()
    return results


async def _close_part(
    db: AsyncSession, p: PaperPortfolioORM, pos: PaperPositionORM, action, cfg: AgentConfig
) -> dict:
    remaining = pos.quantity
    qty = (
        remaining
        if action.fraction_of_remaining >= 1
        else max(1, math.floor(remaining * float(action.fraction_of_remaining)))
    )
    qty = min(qty, remaining)
    price = action.price
    entry = D(str(pos.avg_entry))
    charges = compute_charges(
        side="SELL" if pos.side == "BUY" else "BUY",
        product=pos.product,
        quantity=qty,
        price=price,
        schedule=cfg.fees,
    )
    exit_fees = charges.total
    entry_order = await db.get(PaperOrderORM, pos.entry_order_id)
    entry_fees_total = D(str(entry_order.fees)) if entry_order else D("0")
    entry_fees = (entry_fees_total * qty / pos.original_quantity).quantize(D("0.01"))
    gross = (price - entry) * qty if pos.side == "BUY" else (entry - price) * qty
    net = gross - exit_fees - entry_fees
    cash_delta = (price * qty) - exit_fees if pos.side == "BUY" else -(price * qty) - exit_fees
    kind = "SELL" if pos.side == "BUY" else "BUY"
    await _ledger_append(db, p, kind, pos.symbol, qty, cash_delta, f"exit:{pos.id}:{action.kind}")

    trade_id = uuid.uuid4()
    db.add(
        PaperTradeORM(
            id=trade_id,
            portfolio_id=p.id,
            position_id=pos.id,
            symbol=pos.symbol,
            strategy=pos.strategy,
            quantity=qty,
            entry_price=entry,
            exit_price=price,
            exit_reason=str(action.kind),
            gross_pnl=gross,
            fees=exit_fees + entry_fees,
            net_pnl=net,
            closed_at=_now(),
        )
    )
    await alert_exit(
        db,
        trade_id=trade_id,
        symbol=pos.symbol,
        kind=str(action.kind),
        quantity=qty,
        exit_price=price,
        net_pnl=net,
        strategy=pos.strategy,
    )
    pos.quantity = remaining - qty
    pos.realized_pnl = D(str(pos.realized_pnl)) + net
    pos.invested = entry * pos.quantity
    if action.kind == ExitKind.TARGET1:
        pos.target1_hit = True
        pos.stop_loss = breakeven_stop(
            PositionLevels(
                pos.side, entry, D(str(pos.stop_loss)), D(str(pos.target1)), D(str(pos.target2))
            )
        )
    if pos.quantity == 0:
        pos.is_open = False
        pos.closed_at = _now()
    await log_activity(
        db,
        "execution",
        f"EXIT_{action.kind}",
        pos.symbol,
        {"qty": qty, "price": str(price), "net_pnl": str(net), "position_id": str(pos.id)},
    )
    return {
        "symbol": pos.symbol,
        "kind": str(action.kind),
        "quantity": qty,
        "price": str(price),
        "net_pnl": str(net),
    }


async def reconcile_portfolio(db: AsyncSession, p: PaperPortfolioORM) -> list[str]:
    rows = await db.execute(
        select(PaperTransactionORM)
        .where(PaperTransactionORM.portfolio_id == p.id)
        .order_by(PaperTransactionORM.created_at)
    )
    ledger = Ledger()
    for t in rows.scalars().all():
        ledger.add(LedgerEntry(t.kind, t.symbol, t.quantity, D(str(t.cash_delta)), t.ref))
    stored_positions: dict[str, int] = {}
    for pos in await open_positions(db, p):
        stored_positions[pos.symbol] = stored_positions.get(pos.symbol, 0) + pos.quantity
    return reconcile(ledger, stored_cash=D(str(p.cash)), stored_positions=stored_positions)


async def set_control(db: AsyncSession, p: PaperPortfolioORM, action: str) -> PaperPortfolioORM:
    if action == "pause":
        p.paused = True
    elif action == "resume":
        if p.emergency_stop:
            raise ValueError("emergency stop is active; it cannot be resumed from here")
        p.paused = False
    elif action == "start":
        # Explicit admin start: clears pause and emergency stop together.
        p.paused = False
        p.emergency_stop = False
    elif action == "stop_all":
        p.paused = True
        p.emergency_stop = True
    else:
        raise ValueError(f"unknown control action {action!r}")
    p.updated_at = _now()
    await log_activity(db, "risk", f"CONTROL_{action.upper()}")
    await db.flush()
    return p


async def predictions_for(
    db: AsyncSession, symbol: str | None, limit: int = 100
) -> list[AIPredictionORM]:
    q = select(AIPredictionORM).order_by(AIPredictionORM.predicted_at.desc()).limit(limit)
    if symbol:
        q = q.where(AIPredictionORM.symbol == symbol)
    return list((await db.execute(q)).scalars().all())


def as_day(d: datetime) -> date:
    return d.date()


async def closed_trades_for_report(db: AsyncSession, limit: int = 2000) -> list:
    """Closed paper trades with their position open time, for the win-rate report."""
    from app.domain.services.analytics.winrate import ClosedTrade
    from app.infra.db.agentic_paper_models import PaperPositionORM, PaperTradeORM

    rows = await db.execute(
        select(PaperTradeORM, PaperPositionORM.opened_at)
        .join(PaperPositionORM, PaperPositionORM.id == PaperTradeORM.position_id)
        .order_by(PaperTradeORM.closed_at.desc())
        .limit(limit)
    )
    return [
        ClosedTrade(
            strategy=t.strategy,
            net_pnl=float(t.net_pnl),
            exit_reason=t.exit_reason,
            opened_at=opened,
        )
        for t, opened in rows.all()
    ]
