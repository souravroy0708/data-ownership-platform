"""Application settings, loaded from environment variables (12-factor)."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore")

    # --- App ---------------------------------------------------------------
    app_name: str = "Data Ownership Platform"
    environment: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    api_prefix: str = "/api/v1"
    # Comma-separated in env files (CORS_ORIGINS=http://a,http://b); a JSON list also works.
    # NoDecode stops pydantic-settings from forcing JSON before our validator runs.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])
    log_level: str = "INFO"

    # --- Database ------------------------------------------------------------
    database_url: str = "postgresql+asyncpg://dop:dop@localhost:5432/dop"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False

    # --- Auth ----------------------------------------------------------------
    jwt_secret: str = "change-me-in-production-please-use-64-random-chars-xxxxxxxxxxxx"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    refresh_cookie_name: str = "dop_refresh"
    cookie_secure: bool = False

    # --- Encryption / key store ------------------------------------------------
    # "local": master key from MASTER_KEY_B64 (dev). "aws_kms": AWS KMS key (prod).
    key_store: Literal["local", "aws_kms"] = "local"
    master_key_b64: str = ""  # 32 random bytes, base64. Generate: python scripts/gen_key.py
    master_key_id: str = "local-v1"
    aws_kms_key_id: str = ""
    aws_region: str = "eu-west-2"

    # --- File storage ------------------------------------------------------------
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = "./.storage"
    s3_endpoint_url: str | None = None
    s3_bucket: str = "dop-vault"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_region: str = "us-east-1"
    max_upload_mb: int = 15

    # --- AI negotiation agent -------------------------------------------------------
    # "rules": deterministic negotiator, no LLM needed.
    # "anthropic": Claude called directly (needs ANTHROPIC_API_KEY).
    # "litellm": any model through the LiteLLM gateway.
    ai_provider: Literal["rules", "anthropic", "litellm"] = "rules"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_base_url: str = "https://api.anthropic.com"
    litellm_base_url: str = "http://localhost:4000"
    litellm_api_key: str = "sk-local-dev"
    litellm_model: str = "negotiator"
    ai_timeout_seconds: float = 20.0
    currency: str = "GBP"

    # --- Business rules -----------------------------------------------------------
    request_ttl_days: int = 7  # requests not decided in this time expire
    expiry_sweep_seconds: int = 60

    # --- Bootstrap admin (created on startup if set) -------------------------------
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator(
        "s3_endpoint_url",
        "s3_access_key",
        "s3_secret_key",
        "bootstrap_admin_email",
        "bootstrap_admin_password",
        "anthropic_api_key",
        mode="before",
    )
    @classmethod
    def _empty_is_none(cls, v: object) -> object:
        # "KEY=" in an env file means "not set", not an empty string.
        return None if isinstance(v, str) and not v.strip() else v

    @property
    def ai_model(self) -> str | None:
        """The model the agent uses, for logs and /api/readyz."""
        return {"anthropic": self.anthropic_model, "litellm": self.litellm_model}.get(self.ai_provider)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
