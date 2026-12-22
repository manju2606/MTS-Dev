# Agentic Paper Trading: operations runbook

Paper trading only. No order reaches a real broker. Real broker placement is disabled in code
(`backend/app/core/execution_mode.py`) and is not set by environment variables.

## Switches (Fly.io `mts-backend` secrets)

| Setting | Purpose |
|---|---|
| `AGENTIC_PAPER_ENABLED` | Turns the agent jobs on. Off by default. |
| `AGENTIC_PAPER_NOTIFY_EMAIL` | Recipient for trade emails and reports. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_FROM`, `SMTP_PASSWORD` | Mail server (Hostinger: `smtp.hostinger.com`, port 587). |
| `RESEND_API_KEY` | Alternative mail provider, used if SMTP is not set. |

Set with: `flyctl secrets set -a mts-backend NAME=value`. Use the password yourself, not in chat.

## Engine controls (Agentic Paper Trading page, admin only)

- **Pause:** no new entries. Open positions keep their stops and targets.
- **Start:** clears pause and emergency stop.
- **Stop:** emergency stop. No new entries until Start.
- **Run scan now / Score outcomes:** manual actions.

## Schedule (IST, Monday to Friday, NSE trading days only)

| Time | Agent | What it does |
|---|---|---|
| 08:45 | Pre-market check | Confirms NSE MCP answers. |
| Every minute, 09:15-15:30 | Exit and stop check | Books stop and target hits on open positions. Runs even when paused. |
| Every 5 min, 09:15-15:15 | Scanner and entries | Scores the universe. Places intraday and swing entries that pass the risk checks. |
| 09:20 | BTST entries | Places BTST calls recorded after the last close, at the real open. |
| 15:40 | Post-market | Records tomorrow's BTST calls, scores past predictions, sends the daily report. |
| 15:50 (Fri) | Weekly report | |
| 16:05 | Nightly research | Refreshes two months of price history and reruns the analysis. |
| 1st of month 09:00 | Monthly report | |
| Every 2 min | Email sender | Sends queued emails, with three attempts each. |

Each run is recorded on the page's **Agents** table as OK, SKIPPED (with the reason) or FAILED
(with the error).

## Trade rules (summary)

- BUY and SELL calls come from the scanner and the research model. A call needs its AI score
  (75+ for entries, 80+ for BTST) and a matching trend.
- Intraday long and swing long use the NSE screens. Intraday short is same-day only.
- No overnight shorts, no averaging down, no leverage.
- Risk limits: 0.5% risk per trade, 4 positions, daily loss ₹1,000, weekly loss ₹3,000, exposure ₹80,000.
- Entries stop at 15:15 IST. The engine places nothing outside 09:15-15:30 IST.
- BTST needs a daily model forecast showing at least 65% chance of an up move.

## Data sources

- **NSE MCP** (`mcp.nseindia.in`): live prices, daily history, the top-traded list. Licensed for
  non-commercial use. Paper trading for personal use only.
- Prices are simulated fills from the last traded price plus a 0.05% half-spread. This is an
  assumption, not a measured bid or ask.

## Troubleshooting

- **NSE returns 403:** NSE rate-limits bursts. The client retries with backoff. If a whole
  universe request still fails, the scanner and research reuse the last good list, and the
  Activity log records `UNIVERSE_FALLBACK`.
- **No orders:** check the daily summary (History tab) for the reason per stock. Common reasons:
  not in the screen, the risk checks blocked it, or the engine was paused.
- **No emails:** check the email history on the page. `FAILED` rows show the error. Check the
  mail settings with `flyctl secrets list -a mts-backend`.
- **Agent shows FAILED:** the Agents table gives the error. Fix the cause, then the next run
  records OK.
- **Restart loops:** check `flyctl logs -a mts-backend`. A bad secret value is the usual cause
  (for example, `CORS_ORIGINS` must be a JSON list).

## Known limits

- Probability models are retrained by the nightly research job. Their trained state is kept in
  memory; the forecasts are stored in the database.
- Bid and ask are simulated, not measured.
- No overnight short setups. No live broker orders, by design.
- The mtsmoney.net droplet (DigitalOcean) runs its own copy with its own database and secrets.
  Its agentic trading flag is off.
