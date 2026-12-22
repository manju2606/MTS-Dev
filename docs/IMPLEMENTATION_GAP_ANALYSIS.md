# Implementation gap analysis

Status per module of the seven-module spec, as of 22 Dec 2026.

| # | Module | Status | Gap |
|---|---|---|---|
| 1 | Real-time market intelligence | Partial | Provider abstraction exists only for NSE MCP and yfinance, not a common interface. No real-time breadth (advance/decline, EMA breadth), no sector breakout alerts, no alert outcome store. |
| 2 | Intraday intelligence | Partial | Some intraday logic exists in `liquidity_flow` and `kotegawa_intraday`. Ten strategies are missing as a set. This turn adds tested signal functions for them. Backtests and the live wiring are still missing. |
| 3 | BTST intelligence | Partial | BTST screen, AI score and probability gate exist (agentic). Missing: an independent BTST scoring model, a gap-risk model, and outcome tracking by setup. |
| 4 | Swing intelligence | Partial | Swing screen and `strategy_lab/trend_pullback.py` exist. Missing: a dedicated swing score and a sector/theme filter. |
| 5 | News and catalyst | Partial | News fetcher and sentiment exist in discovery. Missing: a corporate-event feed (results, dividends, bulk deals), event-to-stock mapping, and a freshness check. |
| 6 | Execution quality | Partial | Paper engine records expected and executed price. Missing: slippage statistics per strategy and per fill type, and rejected-order analysis. This turn adds the metric functions. |
| 7 | Opening and closing | Missing | No opening-auction or closing-session model. Opening range exists in `strategy_lab/opening_range_breakout.py`. |
| Items 2–5 (previous spec) | Backtest lab, model lab, portfolio intelligence, observability | Partial or missing | See the earlier roadmap. Not changed by this spec. |

Conflicts to resolve: the spec asks for a Streamlit dashboard, but the repo uses Next.js (see the
reuse matrix). Scoring is defined in two places (agentic and strategy lab).
