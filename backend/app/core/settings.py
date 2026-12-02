from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AGENTSHIELD_", extra="ignore", env_ignore_empty=True
    )

    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    policy_file: Path = Path("backend/policy.json")
    frontend_dist: Path = Path("frontend/dist")

    # Language models. Each list is tried in order: "provider:model,provider:model".
    llm_enabled: bool = True
    llm_mode: Literal["stub", "fake", "provider"] = "stub"
    llm_timeout_seconds: float = Field(default=8, gt=0, le=30)
    llm_max_retries: int = Field(default=1, ge=0, le=3)
    checker_max_input_chars: int = Field(default=50000, gt=0, le=1_000_000)
    assistant_models: str = "gemini:gemini-3.5-flash-lite,gemini:gemini-3.1-flash-lite"
    scanner_models: str = "groq:openai/gpt-oss-120b,groq:openai/gpt-oss-20b"
    critic_models: str = "groq:qwen/qwen3.8-27b,groq:openai/gpt-oss-20b"
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None

    offer_ttl_seconds: int = Field(default=300, gt=0, le=600)
    intent_max_age_seconds: int = Field(default=120, gt=0, le=600)
    webauthn_challenge_ttl_seconds: int = Field(default=120, gt=0, le=600)
    checkout_timeout_seconds: float = Field(default=2, gt=0, le=30)
    db_connect_timeout_seconds: int = Field(default=10, gt=0, le=30)
    db_pool_size: int = Field(default=8, gt=0, le=50)
    daily_timezone: str = "Asia/Ho_Chi_Minh"
    webauthn_rp_id: str = "localhost"
    webauthn_origin: str = "https://localhost:8443"

    # 32 random bytes, base64url without padding. Without it a new key is made at every start.
    offer_signing_seed: SecretStr | None = None
    internal_token: SecretStr | None = None
    session_ttl_seconds: int = Field(default=14 * 24 * 3600, gt=0)
    session_cookie_secure: bool = True
    # Turn on only behind a proxy that sets X-Forwarded-For itself.
    trust_forwarded_for: bool = False
    demo_balance_vnd: int = Field(default=3_450_000, gt=0)
    max_sessions_per_address_per_day: int = Field(default=300, gt=0)
    max_assistant_calls_per_user_per_day: int = Field(default=60, gt=0)

    @field_validator("webauthn_origin")
    @classmethod
    def secure_origin(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.path not in ("", "/"):
            raise ValueError("WebAuthn origin must use HTTPS without a path")
        if parsed.query or parsed.fragment or parsed.username or parsed.password:
            raise ValueError("Invalid WebAuthn origin")
        return value.rstrip("/")

    @field_validator("daily_timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown daily-limit timezone") from exc
        return value
