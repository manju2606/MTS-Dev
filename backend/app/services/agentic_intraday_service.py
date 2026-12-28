"""Intraday entries for the paper engine, from the intraday signal functions.

Bars are 5-minute candles from yfinance (SYMBOL.NS). Only closed candles are used. The live
price comes from the simulated NSE quote, used for the fill. Entries are paper only and pass
through the same risk checks as every other entry (svc.place_entry).

Guards:
- The signal price and the live price must agree within MAX_DRIFT_PCT, because the bars are
  delayed and a stale signal must not open a trade at a different price.
- One intraday entry per symbol per day.
- Every signal is logged with its evidence, whether or not it becomes an order.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper.config import AgentConfig
from app.domain.services.agentic_paper.execution import simulated_quote
from app.domain.services.intraday import signals as S
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc
from app.services.agentic_paper_service import Candidate

log = structlog.get_logger()

IST = ZoneInfo("Asia/Kolkata")
D = Decimal
MAX_DRIFT_PCT = 0.5
BAR_INTERVAL = "5m"
BAR_PERIOD = "5d"
CONCURRENCY = 4


def _closed_only_rows(df) -> list:
    """Drop the last row if its candle is still forming."""
    if len(df) == 0:
        return []
    last_start = df.index[-1]
    now = datetime.now(IST)
    if last_start.tzinfo is None:
        now = now.replace(tzinfo=None)
    rows = df.iloc[:-1] if last_start + _bar_len() > now else df
    return list(rows.iterrows())


def _bar_len():
    from datetime import timedelta

    return timedelta(minutes=5)


def _fetch_sync(symbol: str) -> list[S.Bar]:
    import yfinance as yf

    df = yf.Ticker(f"{symbol}.NS").history(
        period=BAR_PERIOD, interval=BAR_INTERVAL, auto_adjust=False
    )
    rows = _closed_only_rows(df)
    return [
        S.Bar(
            float(r["Open"]),
            float(r["High"]),
            float(r["Low"]),
            float(r["Close"]),
            float(r["Volume"]),
            session=ts.date().isoformat(),
        )
        for ts, r in rows
    ]


FETCH_TIMEOUT_SECONDS = 20


def _fetch_many_sync(symbols: list[str]) -> dict[str, list[S.Bar]]:
    """One bulk download for the whole universe. Much faster than one request per stock."""
    import yfinance as yf

    tickers = [f"{s}.NS" for s in symbols]
    df = yf.download(
        tickers,
        period=BAR_PERIOD,
        interval=BAR_INTERVAL,
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )
    out: dict[str, list[S.Bar]] = {}
    for sym, ticker in zip(symbols, tickers, strict=True):
        try:
            sub = df[ticker] if len(tickers) > 1 else df
        except KeyError:
            continue
        sub = sub.dropna()
        out[sym] = [
            S.Bar(
                float(r["Open"]),
                float(r["High"]),
                float(r["Low"]),
                float(r["Close"]),
                float(r["Volume"]),
                session=ts.date().isoformat(),
            )
            for ts, r in _closed_only_rows(sub)
        ]
    return out


async def fetch_bars(symbol: str) -> list[S.Bar]:
    # yfinance has no timeout of its own; one slow symbol must not stall the whole scan.
    return await asyncio.wait_for(
        asyncio.to_thread(_fetch_sync, symbol), timeout=FETCH_TIMEOUT_SECONDS
    )


def _drift_pct(signal_price: float, live: Decimal) -> float:
    return abs(float(live) - signal_price) / signal_price * 100


def _target2(entry: Decimal, target: Decimal, side: str) -> Decimal:
    """Second target at 1.5 times the distance of the first from entry."""
    distance = target - entry
    return entry + distance * D("1.5")


# Most symbols must fit in this budget; the job limit is 240 seconds and quotes need room after it.
BULK_CHUNK_SIZE = 10
# Caps on outside calls: the job limit is 240 s, and NSE and Yahoo were taking most of it.
FETCH_BUDGET_SECONDS = 90.0
MOVERS_CALL_TIMEOUT_SECONDS = 12.0
MOVERS_BUDGET_SECONDS = 12.0
QUOTE_TIMEOUT_SECONDS = 15.0


async def intraday_entries(
    db: AsyncSession,
    p,
    symbols: list[str],
    *,
    cfg=None,
    timings: dict[str, float] | None = None,
    prices: dict[str, tuple[Decimal, int | None]] | None = None,
) -> list[dict]:
    """Evaluate intraday signals on each symbol and place the valid ones as paper entries.

    Bar fetching has a total time budget: symbols not fetched in time are skipped and logged.
    Each symbol's live quote is fetched once, only when it has a signal, with a time limit.
    """
    from app.domain.services.agentic_paper.config import AgentConfig

    cfg = cfg or AgentConfig()
    timings = timings if timings is not None else {}
    day = datetime.now(IST).date().isoformat()
    sem = asyncio.Semaphore(CONCURRENCY)
    deadline = time.monotonic() + FETCH_BUDGET_SECONDS

    # Bulk downloads in chunks, each with its own time limit inside the budget. A chunk that
    # runs over is dropped, not the whole universe; symbols without bars get a per-stock fetch.
    t = time.monotonic()
    bulk: dict[str, list[S.Bar]] = {}
    for start in range(0, len(symbols), BULK_CHUNK_SIZE):
        remaining = deadline - time.monotonic()
        if remaining <= 1.0:
            break
        chunk = symbols[start : start + BULK_CHUNK_SIZE]
        chunk_started = time.monotonic()
        try:
            got = await asyncio.wait_for(
                asyncio.to_thread(_fetch_many_sync, chunk), timeout=remaining
            )
            bulk.update(got)
            log.info(
                "intraday.bulk.chunk",
                symbols=chunk,
                with_bars=sum(1 for v in got.values() if v),
                secs=round(time.monotonic() - chunk_started, 2),
            )
        except Exception as exc:
            log.warning(
                "intraday.bulk.chunk_failed",
                symbols=chunk,
                error_type=type(exc).__name__,
                error=str(exc)[:300],
                secs=round(time.monotonic() - chunk_started, 2),
                remaining_budget=round(remaining, 2),
            )
            continue
    timings["bulk"] = round(time.monotonic() - t, 2)
    timings["bulk_symbols"] = float(sum(1 for v in bulk.values() if v))

    async def one(sym: str):
        if sym in bulk and bulk[sym]:
            return sym, bulk[sym], None
        async with sem:
            if time.monotonic() >= deadline:
                return sym, [], "fetch budget used up"
            try:
                return sym, await fetch_bars(sym), None
            except Exception as exc:
                return sym, [], str(exc)[:160]

    t = time.monotonic()
    fetched = await asyncio.gather(*(one(s) for s in symbols))
    timings["fetch"] = round(time.monotonic() - t, 2)
    results: list[dict] = []
    entered_today: set[str] = set()
    filled_today = await _filled_intraday_symbols(db, day)
    t = time.monotonic()
    for sym, bars, err in fetched:
        if err:
            await svc.log_activity(db, "intraday", "BARS_UNAVAILABLE", sym, {"error": err})
            continue
        signals = S.evaluate_all(bars)
        if any(sig.side == "SELL" for sig in signals) and not short_eligible(sym):
            await svc.log_activity(
                db,
                "intraday",
                "SHORT_NOT_ELIGIBLE",
                sym,
                {"signals": [sig.strategy for sig in signals if sig.side == "SELL"]},
            )
            signals = [sig for sig in signals if sig.side == "BUY"]
        if not signals:
            continue
        ok, why = confirm_setup(bars, signals)
        if not ok:
            await svc.log_activity(
                db,
                "intraday",
                "SETUP_REJECTED",
                sym,
                {"reason": why, "signals": [sig.strategy for sig in signals]},
            )
            continue
        side = _dominant_side(signals)
        signals = [sig for sig in signals if sig.side == side]
        if len(filled_today) + len(entered_today) >= MAX_ENTRIES_PER_DAY:
            await svc.log_activity(
                db, "intraday", "DAILY_CAP_REACHED", sym, {"cap": MAX_ENTRIES_PER_DAY}
            )
            break
        if len(results) >= MAX_ENTRIES_PER_RUN:
            break
        if prices and sym in prices:
            ltp, volume = prices[sym]
            quote = _quote_from_price(ltp, volume)
        else:
            quote = await _quote_bounded(sym)
        for sig in signals:
            if sym in entered_today:
                break  # one intraday entry per symbol per day
            if sym in filled_today:
                break  # a fill already exists today for this symbol
            # Keyed per 5-minute slot: a rejected attempt must not block the next slot.
            slot = datetime.now(IST).strftime("%H") + str(datetime.now(IST).minute // 5)
            key = f"intraday:{sym}:{day}:{slot}"
            evidence = {
                "strategy": sig.strategy,
                "side": sig.side,
                "entry": sig.entry,
                "stop": sig.stop,
                "target": sig.target,
                **sig.evidence,
            }
            if quote is None or quote.ltp is None:
                await svc.log_activity(db, "intraday", "SIGNAL_NO_QUOTE", sym, evidence)
                continue
            drift = _drift_pct(sig.entry, quote.ltp)
            if drift > MAX_DRIFT_PCT:
                await svc.log_activity(
                    db, "intraday", "SIGNAL_STALE", sym, {**evidence, "drift_pct": round(drift, 3)}
                )
                continue
            entry = D(str(sig.entry))
            cand = Candidate(
                symbol=sym,
                sector="UNKNOWN",
                side=sig.side,
                product="MIS",
                strategy="INTRADAY",
                entry=entry,
                stop_loss=D(str(sig.stop)),
                target1=D(str(sig.target)),
                target2=_target2(entry, D(str(sig.target)), sig.side),
                quote=quote,
                idempotency_key=key,
            )
            res = await svc.place_entry(db, p, cand, cfg=cfg)
            if res.get("status") in ("FILLED", "PARTIAL"):
                entered_today.add(sym)
            await svc.log_activity(
                db, "intraday", "SIGNAL_EVALUATED", sym, {**evidence, "result": str(res)[:300]}
            )
            results.append(
                {"symbol": sym, "strategy": sig.strategy, "side": sig.side, "result": res}
            )
    timings["evaluate"] = round(time.monotonic() - t, 2)
    return results


SHORTLIST_SIZE = 12
# Quality limits: fewer, better entries. A setup needs several checks to agree.
MIN_VOLUME_RATIO = 1.5
STRONG_VOLUME_RATIO = 2.5
MAX_ENTRIES_PER_RUN = 2
MAX_ENTRIES_PER_DAY = 4
RSI_BUY_CEILING = 75.0
RSI_SELL_FLOOR = 25.0


def _rsi14(closes: list[float]) -> float | None:
    if len(closes) < 15:
        return None
    seg = closes[-15:]
    gains = [max(seg[i] - seg[i - 1], 0.0) for i in range(1, 15)]
    losses = [max(seg[i - 1] - seg[i], 0.0) for i in range(1, 15)]
    ag, al = sum(gains) / 14, sum(losses) / 14
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def _dominant_side(signals: list[S.Signal]) -> str:
    """The side with more signals; a tie goes to the side of the strongest (first) signal."""
    buys = sum(1 for sig in signals if sig.side == "BUY")
    sells = len(signals) - buys
    if buys == sells:
        return signals[0].side
    return "BUY" if buys > sells else "SELL"


def confirm_setup(bars: list[S.Bar], signals: list[S.Signal]) -> tuple[bool, str]:
    """Several independent checks must agree before an intraday entry.

    Trend (EMA9 vs EMA21 and price vs VWAP), volume against its 20-bar average, RSI not stretched,
    and either two strategies agreeing or one with strong volume.
    """
    if not signals or len(bars) < 25:
        return False, "not enough bars to confirm"
    side = signals[0].side
    closes = [b.close for b in bars]
    last = bars[-1]
    e9, e21 = S.ema(closes, 9)[-1], S.ema(closes, 21)[-1]
    vwap = S.vwap_series(bars)[-1]
    avg_vol = sum(b.volume for b in bars[-21:-1]) / 20
    ratio = last.volume / avg_vol if avg_vol else 0.0
    rsi = _rsi14(closes)
    if side == "BUY":
        trend_ok = e9 > e21 and last.close > vwap
        rsi_ok = rsi is None or rsi < RSI_BUY_CEILING
    else:
        trend_ok = e9 < e21 and last.close < vwap
        rsi_ok = rsi is None or rsi > RSI_SELL_FLOOR
    if not trend_ok:
        return False, "trend not aligned: EMA9/EMA21 and VWAP disagree with the signal"
    if not rsi_ok:
        return False, f"RSI {rsi:.1f} is stretched for a {side}"
    if ratio < MIN_VOLUME_RATIO:
        return False, f"volume {ratio:.2f}x its 20-bar average; needs {MIN_VOLUME_RATIO}x"
    confluence = len({sig.strategy for sig in signals if sig.side == side}) >= 2
    if not confluence and ratio < STRONG_VOLUME_RATIO:
        return False, "single signal without strong volume"
    basis = "confluence" if confluence else "strong volume"
    return True, f"trend aligned, volume {ratio:.2f}x, RSI {rsi:.0f}, {basis}"


_HALF_SPREAD = AgentConfig().execution.simulated_half_spread_pct


def _traded_quantity(text: object) -> int | None:
    """NSE shows traded quantity as text, e.g. '7.71 L' (lakh) or '1.2 Cr' (crore) or '350000'."""
    if text is None:
        return None
    raw = str(text).replace(",", "").strip()
    scale = 1
    if raw.endswith(" L"):
        scale, raw = 100_000, raw[:-2]
    elif raw.endswith(" Cr"):
        scale, raw = 10_000_000, raw[:-3]
    try:
        return int(float(raw) * scale)
    except ValueError:
        return None


# F&O-eligible symbols seen in NSE's live lists. Only these may be shorted intraday in the cash
# segment. Filled by _live_movers, read by intraday_entries.
_FO_SYMBOLS: set[str] = set()


def short_eligible(symbol: str) -> bool:
    """True only for stocks seen on NSE's F&O list. Unknown stocks are not shorted."""
    return symbol.upper() in _FO_SYMBOLS


MOVERS_CACHE_SECONDS = 300  # reuse a good NSE answer for five minutes instead of calling again
MOVERS_STALE_SECONDS = 1800  # if NSE and the fallback both fail, use a last answer up to 30 min old
_MOVERS_CACHE: dict = {"at": 0.0, "data": {}}


async def _live_movers() -> dict[str, tuple[float, Decimal | None, int | None]]:
    """Shortlist source: NSE movers, cached; falls back to the bhavcopy top-by-value list."""
    now = time.monotonic()
    cached = _MOVERS_CACHE["data"]
    if cached and now - _MOVERS_CACHE["at"] < MOVERS_CACHE_SECONDS:
        return dict(cached)

    movers = await _live_movers_nse()
    if movers:
        _MOVERS_CACHE.update(at=now, data=movers)
        return dict(movers)

    fallback = await _bhavcopy_movers()
    if fallback:
        log.info("intraday.movers.fallback_bhavcopy", count=len(fallback))
        _MOVERS_CACHE.update(at=now, data=fallback)
        return dict(fallback)

    if cached and now - _MOVERS_CACHE["at"] < MOVERS_STALE_SECONDS:
        log.warning("intraday.movers.using_stale_cache", age_secs=round(now - _MOVERS_CACHE["at"]))
        return dict(cached)
    log.warning("intraday.movers.unavailable")
    return {}


async def _bhavcopy_movers() -> dict[str, tuple[float, Decimal | None, int | None]]:
    """Fallback shortlist: the day's most-traded NSE equities, ranked by their % change."""
    from app.infra.nse_mcp.client import bhavcopy_client

    day = datetime.now(IST).date().isoformat()
    try:
        data = await asyncio.wait_for(
            bhavcopy_client.call_tool(
                "get_top_by_volume", {"date": day, "n": 50, "sortBy": "value"}
            ),
            timeout=MOVERS_CALL_TIMEOUT_SECONDS,
        )
    except Exception:
        return {}
    out: dict[str, tuple[float, Decimal | None, int | None]] = {}
    for row in (data or {}).get("stocks") or []:
        sym = str(row.get("symbol") or "").upper()
        pct = row.get("pct_change")
        if not sym or pct is None or row.get("series", "EQ") != "EQ":
            continue
        close = row.get("close")
        volume = row.get("volume")
        out[sym] = (
            abs(float(pct)),
            Decimal(str(close)) if close is not None else None,
            int(volume) if volume is not None else None,
        )
    return out


async def _live_movers_nse() -> dict[str, tuple[float, Decimal | None, int | None]]:
    """NIFTY 50 gainers and losers from NSE: symbol -> (size of move %, last price, volume).

    Both lists are requested together. Each call and the whole step have hard time limits; a slow
    NSE answer gives an empty shortlist instead of holding up the run.
    """
    from app.infra.nse_mcp.client import cmmkt_client

    async def fetch(tool: str) -> dict | None:
        try:
            return await asyncio.wait_for(
                cmmkt_client.call_tool(tool, {}), timeout=MOVERS_CALL_TIMEOUT_SECONDS
            )
        except Exception:
            return None

    try:
        payloads = await asyncio.wait_for(
            asyncio.gather(fetch("cm_get_live_gainers"), fetch("cm_get_live_losers")),
            timeout=MOVERS_BUDGET_SECONDS,
        )
    except TimeoutError:
        return {}

    movers: dict[str, tuple[float, Decimal | None, int | None]] = {}
    for payload in payloads:
        if payload is None:
            continue
        data = (payload or {}).get("data") or {}
        for row in data.get("FOSec", {}).get("data") or []:
            if row.get("symbol"):
                _FO_SYMBOLS.add(str(row["symbol"]).upper())
        rows = (data.get("NIFTY") or {}).get("data") or []
        for row in rows:
            sym = str(row.get("symbol") or "").upper()
            pct = row.get("net_price")
            if not sym or pct is None:
                continue
            ltp = row.get("ltp")
            size = abs(float(pct))
            known = movers.get(sym)
            if known is None or size > known[0]:
                movers[sym] = (
                    size,
                    Decimal(str(ltp)) if ltp is not None else None,
                    _traded_quantity(row.get("trade_quantity")),
                )
    return movers


async def live_shortlist(limit: int = SHORTLIST_SIZE) -> list[str]:
    """Stocks moving most today, largest move first. Empty when NSE gives no movers."""
    movers = await _live_movers()
    return sorted(movers, key=lambda sym: movers[sym][0], reverse=True)[:limit]


async def live_shortlist_prices(
    limit: int = SHORTLIST_SIZE,
) -> dict[str, tuple[Decimal, int | None]]:
    """The same shortlist with NSE's last price and traded volume, so entries need no quote call."""
    movers = await _live_movers()
    ranked = sorted(movers, key=lambda sym: movers[sym][0], reverse=True)[:limit]
    priced: dict[str, tuple[Decimal, int | None]] = {}
    for sym in ranked:
        _, ltp, volume = movers[sym]
        if ltp is not None:
            priced[sym] = (ltp, volume)
    return priced


def _quote_from_price(ltp: Decimal, volume: int | None):
    """A simulated quote from NSE's last traded price and volume (NSE gives no bid or ask)."""
    return simulated_quote(
        ltp=ltp,
        volume=volume,
        age_seconds=0.0,
        half_spread_pct=_HALF_SPREAD,
    )


async def _filled_intraday_symbols(db: AsyncSession, day: str) -> set[str]:
    """Symbols that already have a filled intraday entry today."""
    from sqlalchemy import select

    from app.infra.db.agentic_paper_models import PaperOrderORM

    start = datetime.fromisoformat(day)
    rows = await db.execute(
        select(PaperOrderORM.symbol).where(
            PaperOrderORM.strategy == "INTRADAY",
            PaperOrderORM.status.in_(["FILLED", "PARTIAL"]),
            PaperOrderORM.created_at >= start,
        )
    )
    return set(rows.scalars().all())


async def _quote_bounded(symbol: str):
    try:
        return await asyncio.wait_for(scanner.nse_quote(symbol), timeout=QUOTE_TIMEOUT_SECONDS)
    except TimeoutError:
        return None
