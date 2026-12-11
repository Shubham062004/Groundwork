from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT_ENV = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and root .env."""

    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "Groundwork"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, ge=1, le=65535)
    web_url: str = "http://localhost:5173"
    cors_allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Required infrastructure connections (fail fast if absent)
    database_url: str = Field(min_length=1)
    redis_url: str = Field(min_length=1)

    # Authentication & session cookies
    session_secret: str = Field(min_length=16)
    session_ttl_days: int = Field(default=14, ge=1, le=90)
    cookie_secure: bool = False
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=120)

    # Email delivery
    email_backend: Literal["console", "smtp", "resend"] = "console"
    email_from: str = "Groundwork <no-reply@groundwork.local>"
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = False
    resend_api_key: str | None = None

    # Storage & upload limits
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./storage"
    max_upload_mb: int = Field(default=50, ge=1, le=500)
    max_pages: int = Field(default=500, ge=1, le=5000)

    # Extraction & OCR settings
    ocr_dpi: int = Field(default=300, ge=150, le=600)
    ocr_page_timeout_seconds: int = Field(default=30, ge=5, le=180)
    ocr_low_confidence_threshold: float = Field(default=60.0, ge=0.0, le=100.0)
    tesseract_cmd: str | None = None

    # Embeddings & retrieval
    embedding_model_name: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = Field(default=384, ge=64, le=4096)
    embedding_batch_size: int = Field(default=32, ge=1, le=256)
    retrieval_min_similarity: float = Field(default=0.35, ge=0.0, le=1.0)

    # LLM providers & model tiers
    llm_provider: Literal["anthropic", "openai", "ollama"] = "anthropic"
    llm_model_quality: str = "claude-sonnet-5-5"
    llm_model_fast: str = "claude-haiku-5-5"
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: int = Field(default=60, ge=5, le=300)
    user_monthly_token_limit: int = Field(default=1_000_000, ge=0, le=100_000_000)
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_bucket_name: str = "groundwork"
    s3_region: str = "us-east-1"

    # Optional observability
    sentry_dsn: str | None = None
    health_worker_stale_seconds: int = Field(default=90, ge=5, le=3600)

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return value
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @field_validator(
        "sentry_dsn",
        "s3_endpoint_url",
        "smtp_user",
        "smtp_password",
        "resend_api_key",
        "tesseract_cmd",
        "anthropic_api_key",
        "openai_api_key",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> Settings:
        if self.app_env == "production" and "change-me" in self.session_secret.lower():
            raise ValueError("SESSION_SECRET must be replaced with a secure secret in production")
        return self

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated Settings instance."""
    return Settings()  # type: ignore[call-arg]
