from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://flowhub:flowhub_password@localhost:5432/flowhub"
    REDIS_URL: str = "redis://localhost:6379"
    OPENROUTER_API_KEY: str = ""
    FLOW_MODEL: str = "meta-llama/llama-3.2-3b-instruct:free"
    ADZUNA_APP_ID: str = ""
    ADZUNA_API_KEY: str = ""
    REED_API_KEY: str = ""
    # Optional - Twelve Data for stocks/forex (backend only)
    TWELVE_DATA_API_KEY: str = ""
    SECRET_KEY: str = "dev-secret-key"
    DEBUG: bool = False
    # Explicit CORS allow-list. Use "*" only for local development convenience
    # (credentials are then disabled automatically). See docs/configuration.md.
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    MAX_DAILY_LOSS_PERCENT: float = 2.0
    MAX_CONCURRENT_OPEN_RISK_PERCENT: float = 2.0
    MAX_OPEN_POSITIONS_PER_SYMBOL: int = 1
    # Default per-trade / aggregate risk displayed by the portfolio summary and
    # used as documentation defaults; alerts-only, never auto-executed.
    RISK_PER_TRADE_PERCENT: float = 0.5
    MAX_TOTAL_RISK_PERCENT: float = 2.0
    MACRO_SCAN_INTERVAL_HOURS: int = 4
    MACRO_MODEL: str = "meta-llama/llama-3.2-3b-instruct:free"

    # --- Job Discovery Inbox -------------------------------------------------
    # Comma-separated Greenhouse job-board tokens (explicitly permitted boards).
    # Example: GREENHOUSE_BOARDS="stripe,monzo"
    GREENHOUSE_BOARDS: str = ""
    # Optional JSON allowlist file; when set it takes precedence over
    # GREENHOUSE_BOARDS. See backend/config/discovery_sources.json for schema.
    DISCOVERY_SOURCES_FILE: str = ""
    # Rate limiting / politeness settings for permitted public job board APIs.
    DISCOVERY_REQUEST_TIMEOUT: float = 15.0
    DISCOVERY_REQUEST_DELAY: float = 1.0
    DISCOVERY_MAX_PAGES: int = 3

    # --- Email Updates Inbox (Gmail) -----------------------------------------
    # Gmail API is disabled unless all three OAuth values are provided by the
    # user. No email is ever read, classified, or suggested without them.
    GMAIL_CLIENT_ID: str = ""
    GMAIL_CLIENT_SECRET: str = ""
    GMAIL_REFRESH_TOKEN: str = ""
    # Optional: narrowly-scoped label name (e.g. "JobApplications") to read
    # instead of scanning unrelated mail. When empty a strict query is used.
    GMAIL_LABEL: str = ""
    # Where discovery/email allowlist + source config files live.
    APP_CONFIG_DIR: str = "config"

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()