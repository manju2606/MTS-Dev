# Advanced trading architecture

## Layers
- **Data:** provider adapters (NSE MCP, yfinance, broker where licensed). Each adapter declares
  the data types it supports. Missing data is reported as unavailable; it is never filled in.
- **Intelligence:** regime, multi-timeframe, breadth, sector, sentiment, alerts. Pure functions
  in `app/domain/services/` where possible, so they can be tested without a database.
- **Strategies:** intraday, BTST and swing. Each has its own rules and scoring. Intraday is not
  reused from swing or BTST without its own validation.
- **Risk and execution:** the existing paper engine and risk limits (₹300–₹500 per trade, 4
  positions, ₹1,000 daily loss, ₹3,000 weekly loss, ₹80,000 exposure). No leverage, no averaging
  down. Paper only.
- **Observation:** alerts and outcomes stored; execution quality computed from paper orders.
- **Presentation:** Next.js pages, using the shared APIs.

## Rules
- Every recommendation carries its evidence: the signals met, their values and the model version.
- The 1–3% opportunity range is a screening objective, not a return target or guarantee.
- Historical backtests, paper trades and live observations are stored and shown separately.
