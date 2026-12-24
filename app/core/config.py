"""Application settings loaded and validated via Pydantic Settings.

Enforces fail-fast validation of secrets, CORS rules, debug mode, and
database/rate-limit bounds when running in production or staging.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_MARKERS = frozenset(
    {
        "change_me",
        "changeme",
        "secret",
        "password",
        "replace_with_secure_random_secret",
        "default",
        "insecure",
        "test_password",
        "dev-secret",
    }
)


class Settings(BaseSettings):
    """Runtime configuration backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="LexShield")
    app_env: str = Field(default="development")
    app_debug: bool = Field(default=False)
    app_version: str = Field(default="2.0.0")
    api_v1_prefix: str = Field(default="/api/v1")
    log_level: str = Field(default="INFO")
    enable_docs: bool | None = Field(
        default=None,
        description="Overrides Swagger/ReDoc availability (disabled by default in production).",
    )

    # Database configuration
    database_url: str = Field(
        ...,
        description="PostgreSQL SQLAlchemy URL using postgresql+psycopg://",
    )
    db_pool_size: int = Field(default=10, ge=1, le=200)
    db_max_overflow: int = Field(default=5, ge=0, le=200)
    db_pool_timeout: int = Field(default=10, ge=1)
    db_connect_timeout_seconds: int = Field(default=5, ge=1, le=60)
    db_statement_timeout_ms: int = Field(default=5000, ge=500, le=60000)

    # Redis / Celery configuration
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/0")

    # Authentication & JWT (LEX-001, LEX-005)
    jwt_secret_key: str = Field(
        default="dev-only-ephemeral-change-in-production-32bytes-min!",
        description="Strong HMAC signing secret (>= 32 chars in production).",
    )
    jwt_algorithm: str = Field(default="HS256")
    jwt_issuer: str = Field(default="lexshield")
    jwt_audience: str = Field(default="lexshield-api")
    access_token_expire_minutes: int = Field(default=15, ge=1, le=120)

    # Argon2id parameters (benchmarked/balanced defaults; configurable for production)
    argon2_time_cost: int = Field(default=2, ge=1, le=10)
    argon2_memory_cost_kib: int = Field(default=19456, ge=8192, le=262144)
    argon2_parallelism: int = Field(default=1, ge=1, le=8)
    max_password_length: int = Field(default=128, ge=16, le=256)

    # Distributed rate limiting (LEX-006)
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_failure_mode: str = Field(default="closed")
    login_max_attempts_per_account: int = Field(default=5, ge=1, le=50)
    login_max_attempts_per_ip: int = Field(default=20, ge=1, le=200)
    login_window_seconds: int = Field(default=900, ge=10, le=86400)
    login_cooldown_seconds: int = Field(default=900, ge=10, le=86400)
    api_rate_limit_per_minute: int = Field(default=120, ge=10, le=10000)
    trust_proxy_headers: bool = Field(default=False)
    trusted_proxy_ips: str = Field(default="127.0.0.1")

    # Security headers & CORS (LEX-003)
    allowed_origins: str = Field(default="http://localhost:8080")
    cors_allow_credentials: bool = Field(default=True)
    hsts_enabled: bool = Field(default=False)

    # Observability (LEX-009)
    metrics_enabled: bool = Field(default=True)
    metrics_bearer_token: str | None = Field(default=None)

    # Reservation engine settings (preserved from T1 baseline)
    reservation_ttl_seconds: int = Field(default=900, gt=0)
    expiry_scan_interval_seconds: int = Field(default=30, gt=0)
    expiry_batch_size: int = Field(default=100, gt=0, le=1000)

    max_lock_retries: int = Field(default=3, ge=0, le=10)
    retry_base_delay_seconds: float = Field(default=0.05, gt=0.0, le=2.0)

    # Localization (preserved from T1 baseline)
    default_language: str = Field(default="en")
    supported_languages: str = Field(default="en,hi,gu")

    default_page_size: int = Field(default=20, ge=1, le=100)
    max_page_size: int = Field(default=100, ge=1, le=500)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return upper

    @field_validator("app_env")
    @classmethod
    def normalize_app_env(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"development", "testing", "staging", "production"}
        if normalized not in allowed:
            raise ValueError(f"APP_ENV must be one of {sorted(allowed)}")
        return normalized

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        allowed = {"HS256", "HS384", "HS512"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"JWT_ALGORITHM must be one of {sorted(allowed)}")
        return upper

    @field_validator("rate_limit_failure_mode")
    @classmethod
    def validate_failure_mode(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"closed", "open"}:
            raise ValueError("RATE_LIMIT_FAILURE_MODE must be 'closed' or 'open'")
        return normalized

    @field_validator("default_language")
    @classmethod
    def normalize_default_language(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def validate_security_invariants(self) -> Settings:
        """Fail fast on insecure configurations (especially in production/staging)."""
        if self.default_page_size > self.max_page_size:
            raise ValueError("DEFAULT_PAGE_SIZE cannot exceed MAX_PAGE_SIZE")

        origins = self.allowed_origins_list
        if self.cors_allow_credentials and "*" in origins:
            raise ValueError("Wildcard CORS origin '*' cannot be used with credentials")

        is_prod_like = self.app_env in {"production", "staging"}
        if is_prod_like:
            if self.app_debug:
                raise ValueError("APP_DEBUG must be false in production/staging")

            if self.rate_limit_failure_mode != "closed":
                raise ValueError("RATE_LIMIT_FAILURE_MODE must be 'closed' in production/staging")

            secret_lower = self.jwt_secret_key.strip().lower()
            if len(self.jwt_secret_key.strip()) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 characters in production")
            if any(
                marker in secret_lower for marker in _INSECURE_SECRET_MARKERS
            ) or secret_lower.startswith("dev-only-"):
                raise ValueError("JWT_SECRET_KEY uses an insecure default/placeholder value")

            db_lower = self.database_url.lower()
            if any(marker in db_lower for marker in ("change_me", "test_password", ":password@")):
                raise ValueError("DATABASE_URL contains an insecure default password")

            if self.app_env == "production" and not self.hsts_enabled:
                raise ValueError("HSTS_ENABLED must be true in production")

        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def docs_enabled(self) -> bool:
        if self.enable_docs is not None:
            return self.enable_docs
        return not self.is_production

    @property
    def supported_languages_list(self) -> list[str]:
        return [
            item.strip().lower() for item in self.supported_languages.split(",") if item.strip()
        ]

    @property
    def allowed_origins_list(self) -> list[str]:
        return [item.strip() for item in self.allowed_origins.split(",") if item.strip()]

    @property
    def trusted_proxy_ips_set(self) -> set[str]:
        return {item.strip() for item in self.trusted_proxy_ips.split(",") if item.strip()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
