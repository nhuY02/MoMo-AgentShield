"""Builds the model for each role from configuration, plus the shared answer cache."""

from dataclasses import dataclass

from app.contracts.ports import LLMClient
from app.core.db import Database
from app.core.settings import Settings

from .fake import FakeLLMClient
from .providers import PROVIDERS, ChatCompletionsClient, FallbackClient, Provider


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


def _custom_client(
    role_name: str,
    base_url: str | None,
    model: str | None,
    api_key: str | None,
) -> LLMClient | None:
    if not (base_url and model and api_key):
        return None
    provider = Provider(role_name, base_url.rstrip("/"), "max_tokens")
    return FallbackClient([ChatCompletionsClient(provider, model.strip(), api_key)])


def build_models(settings: Settings) -> Models:
    if settings.llm_mode == "fake":
        fake = FakeLLMClient()
        return Models(fake, fake, fake)
    if settings.llm_mode == "provider":
        assistant = _custom_client(
            settings.assistant_llm_provider or "assistant",
            settings.assistant_llm_base_url,
            settings.assistant_llm_model,
            settings.assistant_llm_api_key.get_secret_value()
            if settings.assistant_llm_api_key
            else None,
        ) or _client(settings, settings.assistant_models)

        checker = _custom_client(
            settings.checker_llm_provider or "checker",
            settings.checker_llm_base_url,
            settings.checker_llm_model,
            settings.checker_llm_api_key.get_secret_value()
            if settings.checker_llm_api_key
            else None,
        )
        return Models(
            assistant=assistant,
            scanner=checker or _client(settings, settings.scanner_models),
            critic=checker or _client(settings, settings.critic_models),
        )
    return Models(None, None, None)
