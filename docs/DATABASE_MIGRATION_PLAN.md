# Database migration plan

Current head: `0016_model_lab`. New migrations would follow in order. None are created in this step.

| Migration | Purpose | Tables | Notes |
|---|---|---|---|
| 0017 (planned) | Market alerts and outcomes | `market_alerts`, `market_alert_outcomes` | Module 1. Alerts keyed by symbol, type and time. Outcomes link to the alert. |
| 0018 (planned) | Intraday signal evaluations | `intraday_signals` | Module 2. Strategy name, parameters, signal time, outcome. Never overwrite a signal; append evaluations. |
| 0019 (planned) | Catalyst events | `corporate_events`, `event_stock_links` | Module 5. Source, event date, published time (for freshness), stock link. |
| 0020 (planned) | Execution quality | `execution_quality_samples` | Module 6. Derived from `paper_orders`; can be computed on demand instead. |

Rules: use NUMERIC for money and prices, UTC in storage and Asia/Kolkata for display, and never
delete historical trading records.
