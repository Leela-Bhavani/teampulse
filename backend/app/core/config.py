"""Application configuration loaded from environment variables."""
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Core ---
    PROJECT_NAME: str = "TeamPulse API"
    API_V1_PREFIX: str = "/api"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # --- Security ---
    SECRET_KEY: str = "dev-secret-key-change-in-production-9f3a7c1b"
    #: optional dedicated key for at-rest encryption (defaults to SECRET_KEY)
    SECRET_ENC_KEY: str = ""
    ALGORITHM: str = "HS256"
    #: access tokens are short-lived; clients rotate them with a refresh token
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    #: absolute lifetime of a refresh-token family (rotation chain)
    REFRESH_TOKEN_FAMILY_MAX_DAYS: int = 30
    PASSWORD_MIN_LENGTH: int = 8

    # --- Auth rate limiting (fixed window, per IP + credential key) ---
    RATE_LIMIT_ENABLED: bool = True
    AUTH_RATE_LIMIT_ATTEMPTS: int = 10
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_MAX_BUCKETS: int = 10_000

    # --- Database ---
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/teampulse"
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10

    # --- CORS ---
    #: comma separated list of allowed frontend origins
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # --- Health engine (configurable rules) ---
    HEALTH_AT_RISK_OVERDUE_TASKS: int = 1
    HEALTH_DELAYED_OVERDUE_TASKS: int = 5
    HEALTH_AT_RISK_SCHEDULE_VARIANCE: float = 15.0  # percentage points
    HEALTH_DELAYED_SCHEDULE_VARIANCE: float = 30.0
    HEALTH_UPCOMING_DEADLINE_DAYS: int = 7
    HEALTH_UPCOMING_COMPLETION_THRESHOLD: float = 75.0

    # --- Workload ---
    WORKLOAD_OVERLOAD_HOURS: float = 40.0
    WORKLOAD_OVERLOAD_TASKS: int = 6
    #: smart distribution engine
    WORKLOAD_HORIZON_DAYS: int = 14
    WORKLOAD_DEFAULT_CAPACITY_HOURS: float = 40.0
    WORKLOAD_OVERLOAD_PERCENT: float = 100.0
    WORKLOAD_WARNING_PERCENT: float = 85.0
    #: a receiver may not exceed this utilisation after receiving a task
    WORKLOAD_TARGET_PERCENT: float = 100.0
    WORKLOAD_URGENT_DUE_DAYS: int = 7
    WORKLOAD_URGENT_MULTIPLIER: float = 1.15
    WORKLOAD_OVERDUE_MULTIPLIER: float = 1.3

    # --- GitHub integration ---
    #: "mock" (default, no network calls) or "live" (official GitHub REST API)
    GITHUB_API_MODE: str = "mock"
    GITHUB_API_BASE_URL: str = "https://api.github.com"
    GITHUB_API_TIMEOUT_SECONDS: float = 10.0
    GITHUB_WEBHOOK_SECRET: str = "dev-github-webhook-secret-change-me"
    GITHUB_REQUESTED_SCOPES: str = "repo"
    #: stop calling GitHub when fewer than this many requests remain in the window
    GITHUB_RATE_LIMIT_FLOOR: int = 5

    # --- Observability ---
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"  # json | console
    SENTRY_DSN: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = 0.0
    APP_VERSION: str = "1.1.0"

    # --- Seed ---
    SEED_ON_STARTUP: bool = False

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
