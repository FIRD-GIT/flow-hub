from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


# Point env file at project root (not relative to CWD)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = str(_PROJECT_ROOT / ".env")


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://flowhub:flowhub_password@localhost:5432/flowhub"
    DATABASE_SCHEMA_MODE: Literal["migrate", "create_all", "none"] = "migrate"
    CLIPPING_WHISPER_MODEL: str = "tiny.en"
    CLIPPING_WHISPER_DEVICE: str = "cpu"
    CLIPPING_WHISPER_COMPUTE_TYPE: str = "int8"
    CLIPPING_MODEL_DIR: str = ""
    CLIPPING_MAX_ASSET_BYTES: int = 2_000_000_000
    CLIPPING_VISUAL_SAMPLE_INTERVAL_MS: int = 1000
    CLIPPING_OUTPUT_DIR: str = "/tmp/flowhub-renders"
    CLIPPING_PROVIDER: str = "local"
    CLIPPING_MONTHLY_BUDGET_USD: float = 0.0
    CLIPPING_EXTERNAL_PROVIDER_ENABLED: bool = False
    CLIPPING_LIVE_STREAM_ENABLED: bool = False
    CLIPPING_PUBLISH_ENABLED: bool = False
    CLIPPING_LIVE_CAPTURE_SECONDS: int = 3600
    YOUTUBE_ACCESS_TOKEN: str = ""
    YOUTUBE_REFRESH_TOKEN: str = ""
    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    TIKTOK_ACCESS_TOKEN: str = ""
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
    MACRO_SCAN_INTERVAL_HOURS: int = 4
    MACRO_API_BASE_URL: str = "https://openrouter.ai/api/v1"
    MACRO_API_KEY: str = ""
    MACRO_MODEL: str = "meta-llama/llama-3.2-3b-instruct:free"
    MACRO_FALLBACK_MODEL: str = "gemini-3.8-flash"
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    # Trading / daemon env vars
    OANDA_TOKEN: str = ""
    OANDA_ACCOUNT_ID: str = ""
    PAPER_EXECUTE: bool = False
    ALGOBARS_WEBHOOK_SECRET: str = ""
    PAPER_RISK_CONFIG_TOKEN: str = ""
    ENABLE_NATIVE_BREAKOUT_SCANNER: bool = False
    PAPER_RISK_PCT: float = 0.015
    PAPER_STARTING_BALANCE: float = 10000.0
    MAX_DAILY_LOSSES: int = 1
    PAPER_DEFAULT_CONTRACT_MULTIPLIER: float = 1.0
    # Default per-trade / aggregate risk displayed by the portfolio summary and
    # used as documentation defaults; alerts-only, never auto-executed.
    RISK_PER_TRADE_PERCENT: float = 0.5
    MAX_TOTAL_RISK_PERCENT: float = 2.0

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

    model_config = SettingsConfigDict(env_file=_ENV_FILE)


settings = Settings()