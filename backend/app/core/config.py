"""Application settings, loaded from environment variables (and an optional .env file).

Nothing environment-specific is hardcoded in the code base: every URL, secret and
limit lives here and can be overridden per deployment.
"""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = Field("development", description="development | test | production")
    app_name: str = "SpendWise API"
    api_prefix: str = "/api"

    database_url: str = "postgresql+psycopg://spendwise:spendwise@localhost:5432/spendwise"
    redis_url: str | None = None

    secret_key: str = DEV_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    refresh_cookie_name: str = "sw_refresh"
    # Secure cookies need HTTPS. Unset = secure only in production.
    cookie_secure: bool | None = None
    cookie_samesite: str = "strict"  # strict works because the SPA and API share one origin (via proxy)

    # Comma-separated list, e.g. "http://localhost:5173,https://app.example.com"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    max_upload_mb: int = 15
    login_rate_limit_per_minute: int = 10
    cache_ttl_seconds: int = 300

    # Optional AI features (Google Gemini). Disabled unless an API key is configured.
    # Get a free key at https://aistudio.google.com/apikey
    gemini_api_key: str | None = None
    ai_model: str = "gemini-3.5-flash-lite"
    ai_max_transactions_per_categorize: int = 150

    # Demo account created by `python -m app.seed`
    demo_email: str = "demo@spendwise.app"
    demo_password: str = "demo12345"

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Hosts such as Neon or Render hand out postgres:// URLs; SQLAlchemy needs the driver named."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix) :]
        return v

    @field_validator("secret_key")
    @classmethod
    def _secret_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("SECRET_KEY must not be empty")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def secure_cookies(self) -> bool:
        return self.environment == "production" if self.cookie_secure is None else self.cookie_secure

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def assert_production_safe(self) -> None:
        if self.environment == "production" and self.secret_key == DEV_SECRET:
            raise RuntimeError("Set a strong SECRET_KEY before running in production.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
