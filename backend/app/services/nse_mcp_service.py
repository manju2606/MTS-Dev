"""NSE MCP dashboard: gathers market data from NSE's MCP servers and runs the horizon screens.

Data freshness: bhavcopy tools are end-of-day; cmmkt quotes are live during market hours
and the last close outside them. Results are cached for CACHE_TTL_SECONDS.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import nullcontext
from dataclasses import asdict
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog

from app.domain.services.nse_mcp.horizons import (
    HORIZONS,
    StockSnapshot,
    TradeIdea,
    evaluate,
    screen,
)
from app.infra.nse_mcp.client import NseMcpError, bhavcopy_client, cmmkt_client

log = structlog.get_logger()

CACHE_TTL_SECONDS = 600
IST = ZoneInfo("Asia/Kolkata")
VALUE_LEADERS = 20
MOVERS_PER_SIDE = 8
CONCURRENCY = 8

DISCLAIMER = (
    "Educational and research output only. Rule-based screens on NSE data, not investment advice "
    "or a recommendation to buy or sell. Consult a SEBI-registered advisor before investing."
)

_cache: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str) -> Any | None:
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1]
    return None


def _cache_put(key: str, value: Any) -> None:
    _cache[key] = (time.monotonic(), value)


def _today() -> str:
    return datetime.now(IST).date().isoformat()


async def _safe(warnings: list[str], label: str, coro: Any) -> Any | None:
    try:
        return await coro
    except NseMcpError as exc:
        warnings.append(f"{label}: {exc}")
        log.warning("nse_mcp_call_failed", label=label, error=str(exc))
        return None


def _f(v: Any) -> float | None:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


# ── market context ────────────────────────────────────────────────────────────


async def _market_context(warnings: list[str], today: str) -> dict[str, Any]:
    mood, wrap, valuation = await asyncio.gather(
        _safe(
            warnings,
            "get_market_mood",
            bhavcopy_client.call_tool("get_market_mood", {"date": today}),
        ),
        _safe(warnings, "cm_get_market_wrap", cmmkt_client.call_tool("cm_get_market_wrap", {})),
        _safe(
            warnings,
            "get_index_valuation",
            bhavcopy_client.call_tool(
                "get_index_valuation", {"indexName": "Nifty 50", "months": 24, "date": today}
            ),
        ),
    )
    mood = mood or {}
    wrap = wrap or {}
    valuation = valuation or {}
    vix = mood.get("india_vix") or {}
    pe = valuation.get("pe") or {}
    return {
        "as_of": mood.get("date"),
        "benchmarks": mood.get("benchmarks", {}),
        "live_benchmark": wrap.get("benchmark"),
        "key_benchmarks": wrap.get("keyBenchmarks", []),
        "wrap_time": wrap.get("nseTimestamp"),
        "index_breadth": mood.get("index_breadth"),
        "stock_breadth": mood.get("stock_breadth"),
        "india_vix": {
            "level": vix.get("level"),
            "change_1d_pct": vix.get("change_1d_pct"),
            "direction_1w": (vix.get("vs_1w_ago") or {}).get("direction"),
            "percentile_1y": (vix.get("range") or {}).get("percentile"),
        },
        "breadth_reading": (mood.get("stock_breadth") or {}).get("reading"),
        "valuation_nifty50": {
            "pe": pe.get("current"),
            "pe_percentile_2y": pe.get("percentile"),
            "pb": (valuation.get("pb") or {}).get("current"),
            "div_yield_pct": (valuation.get("div_yield_pct") or {}).get("current"),
        },
    }


# ── stock universe and enrichment ─────────────────────────────────────────────


async def _universe(warnings: list[str], today: str) -> tuple[list[dict], list[dict], list[dict]]:
    by_value, gainers, losers = await asyncio.gather(
        _safe(
            warnings,
            "get_top_by_volume",
            bhavcopy_client.call_tool(
                "get_top_by_volume", {"date": today, "n": VALUE_LEADERS, "sortBy": "value"}
            ),
        ),
        _safe(
            warnings,
            "get_top_movers(gain)",
            bhavcopy_client.call_tool(
                "get_top_movers", {"date": today, "n": MOVERS_PER_SIDE, "direction": "gain"}
            ),
        ),
        _safe(
            warnings,
            "get_top_movers(loss)",
            bhavcopy_client.call_tool(
                "get_top_movers", {"date": today, "n": MOVERS_PER_SIDE, "direction": "loss"}
            ),
        ),
    )
    value_rows = [s for s in (by_value or {}).get("stocks", []) if s.get("series", "EQ") == "EQ"]
    gain_rows = (gainers or {}).get("stocks", [])
    loss_rows = (losers or {}).get("stocks", [])
    return value_rows, gain_rows, loss_rows


async def _enrich(symbol: str, warnings: list[str], sem: asyncio.Semaphore | None) -> StockSnapshot:
    def bh(tool: str, label: str, **args: Any) -> Any:
        return _safe(
            warnings,
            f"{symbol} {label}",
            bhavcopy_client.call_tool(tool, {"symbol": symbol, **args}),
        )

    async with sem if sem is not None else nullcontext():
        quote, ma20, ma50, ma200, hl, vol, perf, vola = await asyncio.gather(
            _safe(
                warnings,
                f"{symbol} quote",
                cmmkt_client.call_tool("cm_get_stock_quote", {"symbol": symbol}),
            ),
            bh("moving_average", "ma20", days=20),
            bh("moving_average", "ma50", days=50),
            bh("moving_average", "ma200", days=200),
            bh("get_52_week_high_low", "52w"),
            bh("get_volume_analysis", "volume", days=30),
            bh("get_price_performance", "performance"),
            bh("get_volatility", "volatility", days=30),
        )
    stock = (quote or {}).get("stock") or {}
    perf_map = ((perf or {}).get("performance")) or {}
    return StockSnapshot(
        symbol=symbol,
        ltp=_f(stock.get("lastTradedPrice")),
        open=_f(stock.get("openPrice")),
        high=_f(stock.get("highPrice")),
        low=_f(stock.get("lowPrice")),
        prev_close=_f(stock.get("preClosePrice")),
        pct_change=_f(stock.get("perChange")),
        volume=_f(stock.get("volume")),
        avg_volume=_f((vol or {}).get("avg_volume")),
        volume_vs_avg_pct=_f((vol or {}).get("last_vs_avg_pct")),
        ma20=_f(ma20),
        ma50=_f(ma50),
        ma200=_f(ma200),
        high52=_f((hl or {}).get("52w_high")),
        low52=_f((hl or {}).get("52w_low")),
        pos52=_f((hl or {}).get("position_in_range_pct")),
        perf_1w=_f((perf_map.get("1W") or {}).get("return_pct")),
        perf_1m=_f((perf_map.get("1M") or {}).get("return_pct")),
        perf_6m=_f((perf_map.get("6M") or {}).get("return_pct")),
        perf_1y=_f((perf_map.get("1Y") or {}).get("return_pct")),
        ann_vol_pct=_f((vola or {}).get("annualized_volatility_pct")),
        quote_time=stock.get("latestTimestamp"),
    )


def _mover_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": row.get("symbol"),
        "ltp": _f(row.get("close")),
        "pct_change": _f(row.get("pct_change")),
        "volume": _f(row.get("volume")),
        "traded_value": _f(row.get("traded_value")),
    }


def _ideas_payload(ideas: list[TradeIdea]) -> list[dict[str, Any]]:
    out = []
    for i in ideas:
        d = asdict(i)
        d["pass_ratio"] = round(i.pass_ratio, 2)
        out.append(d)
    return out


# ── public API ────────────────────────────────────────────────────────────────


async def _build_uncached() -> dict[str, Any]:
    warnings: list[str] = []
    today = _today()
    market, (value_rows, gain_rows, loss_rows) = await asyncio.gather(
        _market_context(warnings, today),
        _universe(warnings, today),
    )

    seen: dict[str, None] = {}
    for row in [*value_rows, *gain_rows, *loss_rows]:
        sym = row.get("symbol")
        if sym:
            seen.setdefault(sym, None)
    symbols = list(seen)

    sem = asyncio.Semaphore(CONCURRENCY)
    snapshots = await asyncio.gather(*(_enrich(s, warnings, sem) for s in symbols))

    horizons = {h.key: _ideas_payload(screen(snapshots, h.key)) for h in HORIZONS}
    payload = {
        "generated_at": datetime.now(IST).isoformat(timespec="seconds"),
        "trade_date": market.get("as_of") or today,
        "disclaimer": DISCLAIMER,
        "market": market,
        "movers": {
            "gainers": [_mover_row(r) for r in gain_rows],
            "losers": [_mover_row(r) for r in loss_rows],
            "most_active_value": [_mover_row(r) for r in value_rows[:10]],
        },
        "horizon_meta": [
            {"key": h.key, "label": h.label, "side": h.side, "holding_period": h.holding_period}
            for h in HORIZONS
        ],
        "horizons": horizons,
        "universe_size": len(symbols),
        "warnings": warnings[:40],
    }
    _cache_put("dashboard", payload)
    log.info("nse_mcp_dashboard_built", universe=len(symbols), warnings=len(warnings))
    return payload


_build_task: asyncio.Task | None = None


def _log_build_result(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        log.error("nse_mcp_dashboard_build_failed", error=str(task.exception()))


def _ensure_build() -> asyncio.Task:
    """Start a background build unless one is already running."""
    global _build_task
    if _build_task is None or _build_task.done():
        _build_task = asyncio.create_task(_build_uncached())
        _build_task.add_done_callback(_log_build_result)
    return _build_task


async def get_dashboard_status() -> dict[str, Any]:
    """Return cached data immediately; build in the background when there is none or it is stale.

    Never blocks on NSE, so the page responds within the proxy timeout.
    """
    hit = _cache.get("dashboard")
    if hit is not None:
        age = time.monotonic() - hit[0]
        stale = age >= CACHE_TTL_SECONDS
        if stale:
            _ensure_build()
        return {"status": "ready", "stale": stale, "data": hit[1]}
    _ensure_build()
    return {"status": "loading"}


# One slow stock must not hold up the whole scan. A stock that runs past this limit is skipped
# and recorded in the warnings; the rest of the universe is still returned.
SYMBOL_TIMEOUT_SECONDS = 25.0


async def _enrich_bounded(
    symbol: str, warnings: list[str], sem: asyncio.Semaphore, deadline: float | None = None
) -> StockSnapshot | None:
    # The slot is taken first. The time limit then covers only this stock's own fetch, not
    # the time it spends waiting in the queue for a slot.
    async with sem:
        if deadline is not None and time.monotonic() >= deadline:
            warnings.append(f"{symbol} not fetched: scan time budget used up")
            return None
        try:
            return await asyncio.wait_for(
                _enrich(symbol, warnings, None), timeout=SYMBOL_TIMEOUT_SECONDS
            )
        except TimeoutError:
            warnings.append(f"{symbol} skipped: no NSE data within {SYMBOL_TIMEOUT_SECONDS:.0f}s")
            return None


async def snapshot_for_symbols(
    symbols: list[str],
    concurrency: int = CONCURRENCY,
    budget_seconds: float | None = None,
) -> list[StockSnapshot]:
    """Public: enrich a list of symbols with NSE MCP data. Failed fields are left as None.

    Symbols that exceed SYMBOL_TIMEOUT_SECONDS are left out, not waited for.
    """
    warnings: list[str] = []
    sem = asyncio.Semaphore(concurrency)
    deadline = None if budget_seconds is None else time.monotonic() + budget_seconds
    results = await asyncio.gather(
        *(_enrich_bounded(s.upper(), warnings, sem, deadline) for s in symbols)
    )
    return [snap for snap in results if snap is not None]


async def stock_detail(symbol: str) -> dict[str, Any]:
    key = f"symbol:{symbol.upper()}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    warnings: list[str] = []
    sem = asyncio.Semaphore(1)
    snap = await _enrich(symbol.upper(), warnings, sem)
    evaluations = []
    for h in HORIZONS:
        idea = evaluate(snap, h)
        if idea is not None:
            evaluations.append(_ideas_payload([idea])[0])
    payload = {
        "snapshot": asdict(snap),
        "evaluations": evaluations,
        "disclaimer": DISCLAIMER,
        "warnings": warnings,
    }
    _cache_put(key, payload)
    return payload


async def market_mood_summary() -> dict[str, Any]:
    """Public: market mood (indices, VIX, breadth, valuation) for research and dashboards."""
    warnings: list[str] = []
    return await _market_context(warnings, _today())
