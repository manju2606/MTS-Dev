# Existing module reuse matrix

Inspected on 22 Dec 2026 from the `feature/agentic-paper-trading` worktree. No existing file was
changed to produce this matrix.

| Capability | Existing module(s) | Reuse decision |
|---|---|---|
| NSE market data (quotes, history, top lists) | `app/infra/nse_mcp/client.py`, `app/services/nse_mcp_service.py` | Reuse. Primary live source for NSE. Retries 403/429. |
| Historical OHLCV storage | `market_daily_ohlcv` (agentic), `app/infra/market_data/` | Reuse. |
| yfinance index and stock bars | `app/infra/scanner/market_scanner.py`, `app/services/agentic_regime_service.py`, `agentic_mtf_service.py` | Reuse. Observed, delayed-for-intraday. |
| Broker abstraction | `app/infra/brokers/` (zerodha, aliceblue, dhan, upstox, simulated), `kite_rate_limiter.py` | Reuse the rate limiter. Real brokers stay disabled (`app/core/execution_mode.py`). |
| Liquidity and order flow | `app/domain/services/liquidity_flow/` (volume profile, footprint, CVD, depth imbalance, multi-timeframe) | Reuse for Module 2 VWAP and volume checks. |
| Strategy lab (backtest, walk-forward, Monte Carlo, ranking) | `app/domain/services/strategy_lab/` | Reuse. Intraday strategies plug into the same engine. |
| Regime, multi-timeframe, early radar | `agentic_paper/regime.py`, `timeframes.py`, `early.py` | Reuse. |
| Paper trading engine | `agentic_paper/`, `agentic_paper_service.py`, `agentic_paper_scanner.py` | Reuse. |
| Position monitoring | `app/infra/monitoring/position_monitor.py` | Reuse for live stop checks. |
| Sentiment and news | `app/infra/discovery/news_fetcher.py`, `discovery/sentiment.py`, `app/api/v1/market_sources.py` | Reuse for Module 5. Not yet checked for licensing or freshness. |
| Corporate events | `app/api/v1/calendar.py` (event calendar) | Reuse for Module 5 after review. No dedicated corporate-action feed found. |
| Sector strength | `app/api/v1/market_pulse.py` (sector grouping via `SYMBOL_SECTOR`) | Reuse for Module 1 sector rotation. |
| Breadth | `market_pulse.py` (stock breadth `up_pct`) | Partial. Advance/decline and EMA-breadth need building. |
| Scheduler | `app/core/scheduler.py`, `agentic_scheduler.py` (AGENT_JOBS registry) | Reuse. Add jobs to the registry. |
| Monitoring and logs | `agent_job_runs`, `agent_activity_logs`, `market_data_health`, Sentry | Reuse. |
| Redis | Used by the app (16 files reference it); cache layer not inspected in depth | Reuse for cache, after review. |
| Dashboard | Next.js (`frontend/`), ~50 pages, including `/agentic-insights` | Reuse. The spec's Streamlit dashboard is not used: the repo has no Streamlit and a second dashboard would duplicate existing pages. |
| Conflicts | `agentic_paper/scoring.py` and `strategy_lab` both score strategies | Keep separate. Agentic scoring is for live calls, strategy lab for backtests. Do not merge without a decision. |
