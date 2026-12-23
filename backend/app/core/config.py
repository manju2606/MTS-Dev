from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379"
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DB: str = "mts_journal"

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480  # 8h; renewed with a refresh token, see /auth/refresh
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30  # sign-in renews through /auth/refresh

    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Observability — Sentry error tracking (optional; no-ops if unset)
    SENTRY_DSN: str | None = None

    # Observability — shared secret Alertmanager must send so the webhook
    # receiver (reachable at /api/v1/alerting/webhook, which nginx proxies
    # publicly along with the rest of /api/) can't be spammed by strangers.
    ALERTMANAGER_WEBHOOK_SECRET: str | None = None

    # Chartink — shared secret Chartink's scan-alert webhook must send
    # (Authorization: Bearer <secret>) so the receiver at
    # /api/v1/chartink/webhook, also proxied publicly, can't have fake
    # candidates injected by strangers. Same pattern as the Alertmanager
    # secret above.
    CHARTINK_WEBHOOK_SECRET: str | None = None

    # Pine Alerts -- shared secret TradingView's alert "Webhook URL" must
    # carry as a ?token= query param (TradingView alerts can't send custom
    # headers, unlike Chartink/Alertmanager above, so this can't use the
    # Authorization-header pattern those two use) so the receiver at
    # /api/v1/mcx/pine-alerts/webhook, also proxied publicly, can't have fake
    # signals injected by strangers.
    PINE_ALERTS_WEBHOOK_SECRET: str | None = None

    # Liquidity Flow (SMC / order-flow analytics page). Set false to hide the
    # module entirely without touching any other MTS feature.
    ENABLE_LIQUIDITY_AI: bool = True

    # Phase 2
    ANTHROPIC_API_KEY: str | None = None
    PAPER_CAPITAL: float = 100_000.0  # default paper trading capital in INR

    # Email — SMTP (e.g. Gmail with App Password)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None  # your Gmail address
    SMTP_PASSWORD: str | None = None  # Gmail App Password (not your regular password)
    SMTP_FROM: str | None = None  # defaults to SMTP_USER if unset

    # Email — Resend API (alternative to SMTP; used if SMTP_USER is not set)
    RESEND_API_KEY: str | None = None
    RESEND_FROM: str = "noreply@manjutradeaipro.com"

    # Daily report recipient — defaults to SMTP_USER if unset
    REPORT_TO_EMAIL: str | None = None
    # Agentic paper trading (simulated only). Off by default; there is no live-order path at all.
    AGENTIC_PAPER_ENABLED: bool = False
    AGENTIC_PAPER_NOTIFY_EMAIL: str | None = None
    AGENTIC_PAPER_UNIVERSE_MAX: int = 100

    # Phase 3 — Zerodha Kite Connect
    KITE_API_KEY: str | None = None
    KITE_API_SECRET: str | None = None

    # Phase 3 — Upstox
    UPSTOX_API_KEY: str | None = None
    UPSTOX_API_SECRET: str | None = None
    UPSTOX_REDIRECT_URI: str = "http://localhost:3000/broker/upstox/callback"

    # Phase 3 — Alice Blue (ANT)
    ALICEBLUE_APP_CODE: str | None = None
    ALICEBLUE_API_SECRET: str | None = None
    ALICEBLUE_REDIRECT_URI: str = "http://localhost:3000/broker/aliceblue/callback"

    # Phase 3 — Dhan (no app registration; user pastes their own client id +
    # access token generated at web.dhan.co, so no keys needed here)

    # Phase 3 — Zerodha TOTP auto-login (optional). Lets the scheduler
    # replay Kite's own web login every morning instead of requiring a
    # manual click-through (see app/infra/brokers/zerodha_autologin.py).
    # Only takes effect for users who've saved credentials via
    # POST /broker/zerodha/auto-login -- those credentials are encrypted at
    # rest with this key, which must never be committed or reused across
    # environments. Generate one with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    ZERODHA_CREDS_ENCRYPTION_KEY: str | None = None

    # Phase 3 — Shared market-data broker session. MCX/NSE quotes, candles,
    # and predictions are identical for every user, so there's no reason
    # every app user needs their own Zerodha login just to view them -- one
    # connected session (typically the admin's, kept fresh via TOTP
    # auto-login above) serves market data to everyone. Live order
    # placement is unaffected and still always uses the placing user's own
    # connected broker (see app/api/v1/live.py). Optional: if unset, the
    # first currently-connected user's session is used instead (see
    # app/infra/brokers/session_store.get_market_data_broker) -- set this
    # explicitly if more than one real account might be connected at once
    # and you want to pin which one serves market data.
    MARKET_DATA_BROKER_USER_ID: str | None = None


settings = Settings()
