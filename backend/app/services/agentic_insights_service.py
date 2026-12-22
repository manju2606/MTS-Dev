"""Insights for the agentic paper engine: missed opportunities, decision quality, capital
allocation, and the optimizer with its applied-setting switches.

Read-only views, except set_setting, which records an applied override. Simulated trading only.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper import tuning
from app.domain.services.agentic_paper.config import AgentConfig
from app.infra.db.agentic_paper_models import (
    AgentSettingORM,
    AIPredictionORM,
    PaperOrderORM,
    PaperPositionORM,
    PaperTradeORM,
    PredictionOutcomeORM,
    RiskEventORM,
)
from app.services import agentic_paper_service as svc

IST = ZoneInfo("Asia/Kolkata")
D = Decimal
OPTIMIZER_WINDOW_DAYS = 90


def _ist_now() -> datetime:
    """Naive IST wall-clock time, the same convention the engine stores."""
    return datetime.now(IST).replace(tzinfo=None)


async def effective_config(db: AsyncSession) -> AgentConfig:
    """The engine config with the switched-on settings applied. The jobs call this on each run."""
    rows = (
        await db.execute(select(AgentSettingORM).where(AgentSettingORM.applied.is_(True)))
    ).scalars()
    overrides = {r.key: r.value.get("v") for r in rows}
    return tuning.apply_overrides(svc.CFG, overrides)


async def _scan_band_stats(db: AsyncSession, since: datetime) -> dict[str, Any]:
    """Target-hit rate of evaluated BUY scan calls, split at AI score 80."""
    band = case((AIPredictionORM.ai_score >= 80, "80+"), else_="75-79")
    rows = (
        await db.execute(
            select(
                band.label("band"),
                func.count().label("n"),
                func.avg(case((PredictionOutcomeORM.target_hit.is_(True), 1.0), else_=0.0)).label(
                    "hit"
                ),
            )
            .select_from(AIPredictionORM)
            .join(PredictionOutcomeORM, PredictionOutcomeORM.prediction_id == AIPredictionORM.id)
            .where(
                AIPredictionORM.horizon == "scan",
                AIPredictionORM.decision == "BUY",
                AIPredictionORM.ai_score >= 75,
                PredictionOutcomeORM.target_hit.is_not(None),
                PredictionOutcomeORM.evaluated_at >= since,
            )
            .group_by(band)
        )
    ).all()
    out: dict[str, Any] = {}
    for r in rows:
        key = "scan_80_plus" if r.band == "80+" else "scan_75_79"
        out[key] = {"n": int(r.n), "hit": float(r.hit or 0)}
    return out


async def _btst_mid_stats(db: AsyncSession, since: datetime) -> dict[str, Any]:
    row = (
        await db.execute(
            select(
                func.count().label("n"),
                func.avg(case((PredictionOutcomeORM.target_hit.is_(True), 1.0), else_=0.0)).label(
                    "hit"
                ),
            )
            .select_from(AIPredictionORM)
            .join(PredictionOutcomeORM, PredictionOutcomeORM.prediction_id == AIPredictionORM.id)
            .where(
                AIPredictionORM.horizon == "btst",
                AIPredictionORM.decision == "BUY",
                AIPredictionORM.prob_up >= D("0.65"),
                AIPredictionORM.prob_up < D("0.75"),
                PredictionOutcomeORM.target_hit.is_not(None),
                PredictionOutcomeORM.evaluated_at >= since,
            )
        )
    ).one()
    return {"btst_mid": {"n": int(row.n), "hit": float(row.hit or 0)}}


async def _closed_stats(db: AsyncSession) -> dict[str, Any]:
    pnls = [
        D(str(v))
        for v in (
            await db.execute(
                select(PaperTradeORM.net_pnl).order_by(PaperTradeORM.closed_at.desc()).limit(200)
            )
        ).scalars()
    ]
    if not pnls:
        return {"closed": {"n": 0}}
    wins = [p for p in pnls if p > 0]
    losses = [-p for p in pnls if p <= 0]
    return {
        "closed": {
            "n": len(pnls),
            "win_rate": len(wins) / len(pnls),
            "avg_win": float(sum(wins) / len(wins)) if wins else 0.0,
            "avg_loss": float(sum(losses) / len(losses)) if losses else 0.0,
        }
    }


async def optimizer(db: AsyncSession) -> dict[str, Any]:
    cfg = await effective_config(db)
    since = _ist_now() - timedelta(days=OPTIMIZER_WINDOW_DAYS)
    stats: dict[str, Any] = {}
    stats.update(await _scan_band_stats(db, since))
    stats.update(await _btst_mid_stats(db, since))
    stats.update(await _closed_stats(db))
    suggestions = tuning.suggest(cfg, stats)
    by_key = {s.key: s for s in suggestions}

    rows = {r.key: r for r in (await db.execute(select(AgentSettingORM))).scalars()}
    settings = []
    for key, t in tuning.TUNABLES.items():
        row = rows.get(key)
        applied = bool(row and row.applied)
        default = tuning.default_value(svc.CFG, key)
        current = tuning.coerce(key, row.value["v"]) if (applied and row is not None) else default
        sug = by_key.get(key)
        settings.append(
            {
                "key": key,
                "label": t.label,
                "default": float(default),
                "current": float(current),
                "applied": applied,
                "suggestion": (
                    {
                        "suggested": float(sug.suggested),
                        "reason": sug.reason,
                        "sample": sug.sample,
                    }
                    if sug
                    else None
                ),
            }
        )
    return {
        "window_days": OPTIMIZER_WINDOW_DAYS,
        "min_sample": tuning.MIN_SAMPLE,
        "stats": stats,
        "suggestions": [
            {"key": s.key, "suggested": float(s.suggested), "reason": s.reason, "sample": s.sample}
            for s in suggestions
        ],
        "settings": settings,
        "note": "Suggestions only change the engine when you switch them on. Switching off "
        "returns the setting to its default.",
    }


async def set_setting(db: AsyncSession, key: str, applied: bool) -> dict[str, Any]:
    """Switch a suggested setting on (store the current suggestion) or off (back to default)."""
    if key not in tuning.TUNABLES:
        raise ValueError(f"unknown setting: {key}")
    row = await db.get(AgentSettingORM, key)
    if applied:
        opt = await optimizer(db)
        sug = next((s for s in opt["suggestions"] if s["key"] == key), None)
        if sug is None:
            raise ValueError("no current suggestion for this setting, so nothing to apply")
        value = str(tuning.coerce(key, sug["suggested"]))
        if row is None:
            row = AgentSettingORM(key=key, value={"v": value}, applied=True, updated_at=_ist_now())
            db.add(row)
        else:
            row.value = {"v": value}
            row.applied = True
            row.updated_at = _ist_now()
        action = "SETTING_APPLIED"
        detail: dict[str, Any] = {"key": key, "value": value, "reason": sug["reason"]}
    else:
        if row is None:
            row = AgentSettingORM(key=key, value={}, applied=False, updated_at=_ist_now())
            db.add(row)
        row.applied = False
        row.updated_at = _ist_now()
        action = "SETTING_REVERTED"
        detail = {"key": key}
    await svc.log_activity(db, "optimizer", action, None, detail)
    await db.flush()
    return {"key": key, "applied": applied}


async def _risk_codes(db: AsyncSession, since: datetime, symbols: set[str]) -> dict:
    if not symbols:
        return {}
    rows = (
        await db.execute(
            select(RiskEventORM.symbol, RiskEventORM.code, RiskEventORM.created_at)
            .where(RiskEventORM.created_at >= since, RiskEventORM.symbol.in_(symbols))
            .order_by(RiskEventORM.created_at.desc())
        )
    ).all()
    codes: dict[tuple[str, str], str] = {}
    for symbol, code, created in rows:
        codes.setdefault((str(symbol), created.date().isoformat()), str(code))
    return codes


async def missed_opportunities(db: AsyncSession, days: int = 7) -> dict[str, Any]:
    """BUY and SELL calls at or above the entry score that produced no order."""
    cfg = await effective_config(db)
    since = _ist_now() - timedelta(days=days)
    ordered = select(PaperOrderORM.prediction_id).where(PaperOrderORM.prediction_id.is_not(None))
    rows = (
        await db.execute(
            select(AIPredictionORM, PredictionOutcomeORM)
            .outerjoin(
                PredictionOutcomeORM, PredictionOutcomeORM.prediction_id == AIPredictionORM.id
            )
            .where(
                AIPredictionORM.horizon.in_(["scan", "btst"]),
                AIPredictionORM.decision.in_(["BUY", "SELL"]),
                AIPredictionORM.ai_score >= cfg.scan_min_ai_score,
                AIPredictionORM.predicted_at >= since,
                AIPredictionORM.id.not_in(ordered),
            )
            .order_by(AIPredictionORM.predicted_at.desc())
            .limit(3000)
        )
    ).all()

    seen: set[tuple[str, str, str]] = set()
    picked = []
    for pred, outcome in rows:
        key = (pred.symbol, pred.predicted_at.date().isoformat(), pred.decision)
        if key in seen:
            continue
        seen.add(key)
        picked.append((pred, outcome))
        if len(picked) >= 100:
            break

    codes = await _risk_codes(db, since, {p.symbol for p, _ in picked})
    items = []
    for pred, outcome in picked:
        code = codes.get((pred.symbol, pred.predicted_at.date().isoformat()))
        items.append(
            {
                "symbol": pred.symbol,
                "horizon": pred.horizon,
                "decision": pred.decision,
                "ai_score": pred.ai_score,
                "predicted_at": pred.predicted_at.isoformat(timespec="minutes"),
                "reference_price": float(pred.reference_price),
                "reason": code
                or "no order recorded (screen, trend or quote check, or engine paused)",
                "outcome": None
                if outcome is None
                else {
                    "return_pct": float(outcome.actual_return_pct),
                    "target_hit": outcome.target_hit,
                    "stop_hit": outcome.stop_hit,
                },
            }
        )
    evaluated = [i for i in items if i["outcome"] is not None]
    return {
        "days": days,
        "min_score": cfg.scan_min_ai_score,
        "count": len(items),
        "evaluated": len(evaluated),
        "would_have_hit_target": sum(
            1 for i in evaluated if i["outcome"] is not None and i["outcome"]["target_hit"]
        ),
        "items": items,
    }


async def decision_quality(db: AsyncSession, days: int = 30) -> dict[str, Any]:
    """Accuracy of evaluated calls, grouped by horizon, decision and AI-score band."""
    since = _ist_now() - timedelta(days=days)
    band = case(
        (AIPredictionORM.ai_score >= 90, "90+"),
        (AIPredictionORM.ai_score >= 80, "80-89"),
        (AIPredictionORM.ai_score >= 75, "75-79"),
        else_="<75",
    )
    rows = (
        await db.execute(
            select(
                AIPredictionORM.horizon,
                AIPredictionORM.decision,
                band.label("band"),
                func.count().label("n"),
                func.avg(
                    case((PredictionOutcomeORM.direction_correct.is_(True), 1.0), else_=0.0)
                ).label("direction"),
                func.avg(case((PredictionOutcomeORM.target_hit.is_(True), 1.0), else_=0.0)).label(
                    "target"
                ),
                func.avg(case((PredictionOutcomeORM.stop_hit.is_(True), 1.0), else_=0.0)).label(
                    "stop"
                ),
            )
            .select_from(AIPredictionORM)
            .join(PredictionOutcomeORM, PredictionOutcomeORM.prediction_id == AIPredictionORM.id)
            .where(
                AIPredictionORM.decision.in_(["BUY", "SELL"]),
                PredictionOutcomeORM.evaluated_at >= since,
            )
            .group_by(AIPredictionORM.horizon, AIPredictionORM.decision, band)
            .order_by(AIPredictionORM.horizon, AIPredictionORM.decision, band)
        )
    ).all()
    groups = [
        {
            "horizon": r.horizon,
            "decision": r.decision,
            "band": r.band,
            "n": int(r.n),
            "direction_accuracy": round(float(r.direction or 0), 3),
            "target_rate": round(float(r.target or 0), 3),
            "stop_rate": round(float(r.stop or 0), 3),
        }
        for r in rows
    ]
    alerts = [
        f"{g['horizon']} {g['decision']} {g['band']}: direction accuracy "
        f"{g['direction_accuracy']:.0%} over {g['n']} calls, below 45%."
        for g in groups
        if g["n"] >= tuning.MIN_SAMPLE and g["direction_accuracy"] < 0.45
    ]
    return {"days": days, "min_sample": tuning.MIN_SAMPLE, "groups": groups, "alerts": alerts}


async def allocation(db: AsyncSession) -> dict[str, Any]:
    """Where the paper capital sits, by strategy, and how much of each loss budget is used."""
    cfg = await effective_config(db)
    p = await svc.get_or_create_portfolio(db)
    now = _ist_now()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = day_start - timedelta(days=day_start.weekday())

    open_rows = (
        (
            await db.execute(
                select(PaperPositionORM).where(
                    PaperPositionORM.portfolio_id == p.id, PaperPositionORM.is_open.is_(True)
                )
            )
        )
        .scalars()
        .all()
    )
    trades = (
        (
            await db.execute(
                select(PaperTradeORM)
                .where(PaperTradeORM.portfolio_id == p.id)
                .order_by(PaperTradeORM.closed_at.desc())
                .limit(2000)
            )
        )
        .scalars()
        .all()
    )

    by_strategy: dict[str, dict[str, Any]] = {}

    def bucket(name: str) -> dict[str, Any]:
        return by_strategy.setdefault(
            name,
            {
                "strategy": name,
                "open_positions": 0,
                "invested": D("0"),
                "closed": 0,
                "wins": 0,
                "net_pnl": D("0"),
            },
        )

    for pos in open_rows:
        b = bucket(pos.strategy)
        b["open_positions"] += 1
        b["invested"] += D(str(pos.invested))
    for t in trades:
        b = bucket(t.strategy)
        b["closed"] += 1
        b["wins"] += 1 if t.net_pnl > 0 else 0
        b["net_pnl"] += D(str(t.net_pnl))

    invested_total = sum((D(str(pos.invested)) for pos in open_rows), D("0"))
    strategies = []
    for b in sorted(by_strategy.values(), key=lambda x: x["strategy"]):
        strategies.append(
            {
                "strategy": b["strategy"],
                "open_positions": b["open_positions"],
                "invested": float(b["invested"]),
                "share_of_invested_pct": round(float(b["invested"] / invested_total * 100), 1)
                if invested_total
                else 0.0,
                "closed_trades": b["closed"],
                "win_rate": round(b["wins"] / b["closed"], 3) if b["closed"] else None,
                "net_pnl": float(b["net_pnl"]),
            }
        )

    def realized_since(since: datetime) -> Decimal:
        return sum((D(str(t.net_pnl)) for t in trades if t.closed_at >= since), D("0"))

    daily_loss = -realized_since(day_start)
    weekly_loss = -realized_since(week_start)
    return {
        "cash": float(p.cash),
        "starting_capital": float(cfg.limits.starting_capital),
        "invested": float(invested_total),
        "max_exposure": float(cfg.limits.max_exposure),
        "exposure_used_pct": round(float(invested_total / cfg.limits.max_exposure * 100), 1),
        "open_positions": len(open_rows),
        "max_open_positions": cfg.limits.max_open_positions,
        "loss_budgets": {
            "daily": {
                "limit": float(cfg.limits.max_daily_loss),
                "used": float(max(daily_loss, D("0"))),
            },
            "weekly": {
                "limit": float(cfg.limits.max_weekly_loss),
                "used": float(max(weekly_loss, D("0"))),
            },
        },
        "by_strategy": strategies,
    }
