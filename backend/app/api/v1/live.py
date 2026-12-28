"""Live trading endpoints — routes orders through the user's connected broker."""

import asyncio
from dataclasses import asdict
from datetime import datetime
from functools import partial

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from app.api.deps import AISignalDep, CurrentUser, RiskDep, WatchlistDep, require_role
from app.core.execution_mode import REAL_BROKER_BLOCK_MESSAGE
from app.domain.models.ai_signal import AISignal
from app.domain.models.order import LiveOrder
from app.domain.models.user import UserRole
from app.domain.models.watchlist import WatchlistItem
from app.domain.services.live_positions import build_positions, normalise_symbol, open_position_rows
from app.domain.services.trade_gate import check_order_gate
from app.infra.brokers import session_store
from app.infra.brokers.simulated import SimulatedBroker
from app.infra.db.repositories.order_repo import OrderRepository

log = structlog.get_logger()

router = APIRouter(prefix="/live", tags=["live-trading"])

_trader_or_admin = Depends(require_role(UserRole.ADMIN, UserRole.TRADER))


async def _get_broker(user_id: str):
    broker = await session_store.get(user_id)
    return broker if broker is not None else SimulatedBroker()


async def _open_positions_for(user_id) -> list[dict]:
    """Open positions come from saved orders, so they survive restarts and match the watchlist."""
    orders = await OrderRepository().list_by_user(str(user_id), limit=2000)
    return open_position_rows(build_positions(orders))


async def _add_filled_to_watchlist(
    repo: WatchlistDep, user_id, symbol: str, exchange: str
) -> None:
    """A filled trade puts its stock on the first watchlist, so the watchlist shows its P&L."""
    wl_symbol = symbol if "." in symbol else f"{symbol}.{'BO' if exchange == 'BSE' else 'NS'}"
    try:
        watchlists = await repo.list_watchlists(user_id)
        item = WatchlistItem(
            user_id=user_id,
            symbol=wl_symbol,
            exchange=exchange,
            watchlist_id=watchlists[0].id if watchlists else None,
        )
        if watchlists:
            await repo.add_item(item)
        else:
            await repo.add(item)
    except IntegrityError:
        pass  # already on the watchlist
    except Exception as exc:  # the trade is already recorded; do not fail it over the watchlist
        log.warning("live.watchlist_add_failed", symbol=wl_symbol, error=str(exc))


def _serialize_order(order: LiveOrder) -> dict:
    d = asdict(order)
    d["id"] = str(d["id"])
    d["user_id"] = str(d["user_id"])
    if d.get("fill_time") and isinstance(d["fill_time"], datetime):
        d["fill_time"] = d["fill_time"].isoformat()
    d["created_at"] = order.created_at.isoformat()
    return d


class PlaceOrderRequest(BaseModel):
    symbol: str
    signal: str  # BUY | SELL
    quantity: int
    order_type: str = "MARKET"
    price: float | None = None
    stop_loss: float | None = None
    target: float | None = None
    # Non-empty reason = force the order past the AI-signal checks. Risk checks still apply.
    override_reason: str | None = None


def _latest_signal_for(signals: list[AISignal], symbol: str) -> AISignal | None:
    wanted = normalise_symbol(symbol)
    for s in signals:  # list_by_user returns newest first
        if normalise_symbol(s.symbol) == wanted:
            return s
    return None


@router.post("/orders", status_code=status.HTTP_201_CREATED, dependencies=[_trader_or_admin])
async def place_live_order(
    body: PlaceOrderRequest,
    current_user: CurrentUser,
    risk_engine: RiskDep,
    watchlist_repo: WatchlistDep,
    ai_signal_repo: AISignalDep,
) -> dict:
    signal = body.signal.upper()
    if signal not in ("BUY", "SELL"):
        raise HTTPException(status_code=400, detail="signal must be BUY or SELL")

    override_reason = (body.override_reason or "").strip() or None
    override = override_reason is not None

    # Pre-trade gate: stop/target/price, AI direction, recency and confidence.
    recent = await ai_signal_repo.list_by_user(current_user.id, limit=500)
    gate = check_order_gate(
        signal=signal,
        price=body.price,
        stop_loss=body.stop_loss,
        target=body.target,
        latest_ai=_latest_signal_for(recent, body.symbol),
        now=datetime.utcnow(),
        override=override,
    )
    reasons = list(gate.reasons)

    # Risk engine always runs when the levels are present; an override does not skip it.
    if body.stop_loss is not None and body.target is not None and body.price is not None:
        risk = risk_engine.validate_trade(
            signal=signal,
            entry=body.price,
            stop_loss=body.stop_loss,
            target=body.target,
            quantity=body.quantity,
        )
        if not risk.passed:
            reasons.extend(risk.violations)

    if reasons:
        raise HTTPException(status_code=422, detail="Order blocked: " + "; ".join(reasons))

    if override:
        log.warning(
            "live.ai_gate_overridden",
            user_id=str(current_user.id),
            symbol=body.symbol.upper(),
            signal=signal,
            reason=override_reason,
        )

    sym = body.symbol.upper()
    exchange = "BSE" if sym.endswith(".BO") else "NSE"
    broker = await _get_broker(str(current_user.id))
    if broker.name != "simulated":
        # Real broker orders are disabled: this platform is paper trading only.
        raise HTTPException(status_code=403, detail=REAL_BROKER_BLOCK_MESSAGE)

    repo = OrderRepository()

    # Record the attempt before the broker is called, so every order that reaches the broker
    # has a saved record. If the record cannot be written, the order is not placed.
    pending = LiveOrder(
        user_id=current_user.id,
        symbol=sym,
        exchange=exchange,
        signal=signal,
        quantity=body.quantity,
        order_type=body.order_type,
        broker=broker.name,
        price=body.price,
        status="pending",
        stop_loss=body.stop_loss,
        target=body.target,
        override_reason=override_reason,
    )
    try:
        await repo.save(pending, required=True)
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Could not record the order, so it was not placed"
        ) from exc

    try:
        order = await broker.place_order(
            user_id=str(current_user.id),
            symbol=sym,
            exchange=exchange,
            signal=signal,
            quantity=body.quantity,
            order_type=body.order_type,
            price=body.price,
        )
    except Exception as exc:
        await repo.update_status(str(pending.id), "rejected")
        raise HTTPException(status_code=502, detail=f"Broker error: {exc}") from exc

    # One record per attempt: the broker's result takes over the pending record's id.
    order.id = pending.id
    order.broker_order_id = str(pending.id)
    order.stop_loss = body.stop_loss
    order.target = body.target
    order.override_reason = override_reason
    await repo.save(order)

    if order.status == "filled":
        await _add_filled_to_watchlist(watchlist_repo, current_user.id, order.symbol, exchange)

    from app.infra.notifications.push import fire as notif_fire
    from app.infra.webhooks.dispatcher import fire as wh_fire

    wh_fire(
        "trade.executed",
        {
            "symbol": order.symbol,
            "signal": signal,
            "quantity": body.quantity,
            "broker": broker.name,
            "order_type": body.order_type,
        },
    )
    notif_fire(
        str(current_user.id),
        "trade.executed",
        f"Trade executed: {signal} {order.symbol}",
        f"{signal} {body.quantity} × {order.symbol} via {broker.name}",
        "/live",
    )

    return _serialize_order(order)


@router.get("/orders")
async def list_orders(current_user: CurrentUser) -> list[dict]:
    repo = OrderRepository()
    orders = await repo.list_by_user(str(current_user.id))
    if orders:
        return [_serialize_order(o) for o in orders]
    # Fall back to in-memory (for simulated broker in same session)
    broker = await _get_broker(str(current_user.id))
    if hasattr(broker, "_orders"):
        return [_serialize_order(o) for o in broker._orders.values()]
    return []


@router.delete("/orders/{broker_order_id}", dependencies=[_trader_or_admin])
async def cancel_order(broker_order_id: str, current_user: CurrentUser) -> dict:
    broker = await _get_broker(str(current_user.id))
    cancelled = await broker.cancel_order(broker_order_id)
    if not cancelled:
        raise HTTPException(status_code=404, detail="Order not found or already terminal")
    repo = OrderRepository()
    await repo.update_status(broker_order_id, "cancelled")
    return {"cancelled": True, "broker_order_id": broker_order_id}


@router.get("/positions")
async def positions(current_user: CurrentUser) -> list[dict]:
    pos = await _open_positions_for(current_user.id)
    if not pos:
        return []

    # Enrich with live price and unrealised P&L
    import yfinance as yf

    async def _enrich(p: dict) -> dict:
        sym = p.get("symbol", "")
        avg = float(p.get("avg_price", 0))
        qty = int(p.get("quantity", 0))
        try:
            loop = asyncio.get_event_loop()
            ticker_sym = sym if sym.endswith((".NS", ".BO")) else f"{sym}.NS"
            info = await loop.run_in_executor(
                None, partial(lambda s: yf.Ticker(s).fast_info, ticker_sym)
            )
            ltp = float(
                getattr(info, "last_price", None) or getattr(info, "previous_close", None) or avg
            )
        except Exception:
            ltp = avg
        signal = p.get("signal", "BUY")
        pnl = (ltp - avg) * qty if signal == "BUY" else (avg - ltp) * qty
        pnl_pct = (pnl / (avg * qty) * 100) if avg * qty > 0 else 0.0
        return {**p, "ltp": round(ltp, 2), "pnl": round(pnl, 2), "pnl_pct": round(pnl_pct, 2)}

    enriched = await asyncio.gather(*[_enrich(p) for p in pos], return_exceptions=True)
    return [e for e in enriched if isinstance(e, dict)]


@router.get("/pnl")
async def pnl(current_user: CurrentUser) -> dict:
    broker = await _get_broker(str(current_user.id))
    pos_raw = await _open_positions_for(current_user.id)
    total_value = sum(p.get("quantity", 0) * p.get("avg_price", 0) for p in pos_raw)
    return {
        "broker": broker.name,
        "open_positions": len(pos_raw),
        "total_invested": round(total_value, 2),
    }
