from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGENTSHIELD_", extra="ignore")

    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    policy_file: Path = Path("backend/policy.json")
    llm_enabled: bool = True
    llm_mode: Literal["stub", "fake", "provider"] = "stub"
    llm_timeout_seconds: float = Field(default=3, gt=0, le=30)
    llm_max_retries: int = Field(default=1, ge=0, le=3)
    checker_max_input_chars: int = Field(default=50000, gt=0, le=1_000_000)
    offer_ttl_seconds: int = Field(default=120, gt=0, le=600)
    intent_max_age_seconds: int = Field(default=120, gt=0, le=600)
    webauthn_challenge_ttl_seconds: int = Field(default=120, gt=0, le=600)
    checkout_timeout_seconds: float = Field(default=2, gt=0, le=30)
    db_connect_timeout_seconds: int = Field(default=3, gt=0, le=30)
    daily_timezone: str = "Asia/Ho_Chi_Minh"
    webauthn_rp_id: str = "localhost"
    webauthn_origin: str = "https://localhost:8443"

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
