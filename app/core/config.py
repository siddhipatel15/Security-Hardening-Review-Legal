"""Application settings loaded and validated via Pydantic Settings."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="Inventory Reservation Engine")
    app_env: str = Field(default="development")
    app_debug: bool = Field(default=False)
    app_version: str = Field(default="1.0.0")
    log_level: str = Field(default="INFO")

    database_url: str = Field(
        ...,
        description="PostgreSQL SQLAlchemy URL using postgresql+psycopg://",
    )
    db_pool_size: int = Field(default=20, ge=1, le=200)
    db_max_overflow: int = Field(default=30, ge=0, le=200)
    db_pool_timeout: int = Field(default=30, ge=1)

    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/0")

    reservation_ttl_seconds: int = Field(default=900, gt=0)
    expiry_scan_interval_seconds: int = Field(default=30, gt=0)
    expiry_batch_size: int = Field(default=100, gt=0, le=1000)

    max_lock_retries: int = Field(default=3, ge=0, le=10)
    retry_base_delay_seconds: float = Field(default=0.05, gt=0.0, le=2.0)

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

    @field_validator("default_language")
    @classmethod
    def normalize_default_language(cls, value: str) -> str:
        return value.strip().lower()

    @property
    def supported_languages_list(self) -> list[str]:
        return [
            item.strip().lower() for item in self.supported_languages.split(",") if item.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
