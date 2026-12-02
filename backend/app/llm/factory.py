"""Builds the model for each role from configuration, plus the shared answer cache."""

from dataclasses import dataclass

from app.contracts.ports import LLMClient
from app.core.db import Database
from app.core.settings import Settings

from .fake import FakeLLMClient
from .providers import PROVIDERS, ChatCompletionsClient, FallbackClient


@dataclass(frozen=True)
class Models:
    assistant: LLMClient | None
    scanner: LLMClient | None
    critic: LLMClient | None


class DatabaseCache:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, key: str) -> str | None:
        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT content FROM agentshield.llm_cache WHERE cache_key = %s", (key,)
            ).fetchone()
        return row["content"] if row else None

    def put(self, key: str, content: str) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT INTO agentshield.llm_cache (cache_key, content) VALUES (%s, %s) "
                "ON CONFLICT DO NOTHING",
                (key, content),
            )


def _client(settings: Settings, spec: str) -> LLMClient | None:
    keys = {
        "gemini": settings.gemini_api_key,
        "groq": settings.groq_api_key,
        "openai": settings.openai_api_key,
        "openrouter": settings.openrouter_api_key,
    }
    clients: list[LLMClient] = []
    for entry in filter(None, (item.strip() for item in spec.split(","))):
        name, _, model = entry.partition(":")
        if name not in PROVIDERS or not model:
            raise ValueError(f"Unknown model entry: {entry}")
        key = keys[name]
        if key and key.get_secret_value():
            clients.append(ChatCompletionsClient(PROVIDERS[name], model, key.get_secret_value()))
    return FallbackClient(clients) if clients else None


def build_models(settings: Settings) -> Models:
    if settings.llm_mode == "fake":
        fake = FakeLLMClient()
        return Models(fake, fake, fake)
    if settings.llm_mode == "provider":
        return Models(
            assistant=_client(settings, settings.assistant_models),
            scanner=_client(settings, settings.scanner_models),
            critic=_client(settings, settings.critic_models),
        )
    return Models(None, None, None)
