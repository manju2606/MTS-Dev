# Implementation roadmap

Order follows dependencies. Items marked done are merged on `main` or on the feature branch.

1. Architecture documents. Done in this step (five files under `docs/`).
2. Intraday signal functions (Module 2, pure, tested). Done in this step.
3. Execution-quality metrics (Module 6, pure, tested). Done in this step.
4. Market breadth and sector strength (Module 1), built on `market_pulse` data.
5. Alert engine and outcome store (Module 1), with migration 0017.
6. Wire intraday signals into the strategy lab and backtests (Module 2).
7. BTST and swing scoring models (Modules 3 and 4).
8. Corporate-event feed and catalyst mapping (Module 5), with migration 0019.
9. Opening and closing session model (Module 7).
10. Unified dashboard pages for each module on the existing Next.js app.

Not in scope until the spec owner confirms: live broker order placement (disabled by code) and
any use of data not licensed for this purpose.
