"""OpenAI-compatible chat completions, with ordered fallback between models and vendors."""

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.contracts.models import LLMRequest, LLMResponse
from app.contracts.ports import LLMClient

from .base import LLMError, RateLimited

MAX_OUTPUT_TOKENS = 2000


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    token_field: str = "max_completion_tokens"


PROVIDERS = {
    "gemini": Provider(
        "gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "max_tokens"
    ),
    "groq": Provider("groq", "https://api.groq.com/openai/v1"),
    "openai": Provider("openai", "https://api.openai.com/v1"),
    "openrouter": Provider("openrouter", "https://openrouter.ai/api/v1", "max_tokens"),
}


def _tuning(provider: str, model: str) -> dict[str, Any]:
    """Keep answers short and fast. Dropped once if the provider rejects a field."""
    if provider == "groq" and "gpt-oss" in model:
        return {"temperature": 0, "reasoning_effort": "low", "include_reasoning": False}
    if provider == "groq" and "qwen" in model:
        return {"temperature": 0, "reasoning_effort": "none", "reasoning_format": "hidden"}
    if provider == "gemini":
        return {"temperature": 0, "reasoning_effort": "low"}
    if provider == "openai":
        return {"reasoning_effort": "low"}
    return {"temperature": 0}


class ChatCompletionsClient:
    def __init__(
        self,
        provider: Provider,
        model: str,
        api_key: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = f"{provider.name}:{model}"
        self._provider, self._model, self._key = provider, model, api_key
        self._transport = transport

    async def complete_json(self, request: LLMRequest) -> LLMResponse:
        body = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.untrusted_input},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": request.output_schema},
            },
        }
        tuning = _tuning(self._provider.name, self._model)
        tuning[self._provider.token_field] = MAX_OUTPUT_TOKENS
        try:
            async with httpx.AsyncClient(
                timeout=request.timeout_seconds, transport=self._transport
            ) as http:
                response = await self._post(http, body | tuning)
                if response.status_code == 400:
                    response = await self._post(http, body)
                if response.status_code == 400:
                    response = await self._post(http, self._plain_json(body, request))
            return self._read(response)
        except httpx.HTTPError as exc:
            # Exceptions from httpx can quote headers; keep the key out of any log.
            raise LLMError(f"{self.name}: {type(exc).__name__}") from None

    @staticmethod
    def _plain_json(body: dict[str, Any], request: LLMRequest) -> dict[str, Any]:
        """For providers without JSON schemas. The answer is validated on our side anyway."""
        schema = json.dumps(request.output_schema, ensure_ascii=False)
        order = f"Chỉ trả về một JSON đúng schema này: {schema}"
        system = "\n\n".join([request.system_prompt, order])
        return body | {
            "messages": [{"role": "system", "content": system}, body["messages"][1]],
            "response_format": {"type": "json_object"},
        }

    async def _post(self, http: httpx.AsyncClient, body: dict[str, Any]) -> httpx.Response:
        return await http.post(
            f"{self._provider.base_url}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {self._key}"},
        )

    def _read(self, response: httpx.Response) -> LLMResponse:
        if response.status_code == 429:
            try:
                seconds = float(response.headers.get("retry-after", "20"))
            except ValueError:
                seconds = 20.0
            raise RateLimited(min(max(seconds, 1.0), 300.0))
        if response.status_code >= 400:
            raise LLMError(f"{self.name}: HTTP {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise LLMError(f"{self.name}: unexpected response") from None
        if not isinstance(content, str) or not content.strip():
            raise LLMError(f"{self.name}: empty answer")
        return LLMResponse(content=content)


class FallbackClient:
    """Tries each model in order and skips one that recently hit its limit."""

    def __init__(self, clients: list[LLMClient]) -> None:
        self._clients = clients
        self._resting_until: dict[int, float] = {}

    async def complete_json(self, request: LLMRequest) -> LLMResponse:
        failure: LLMError = LLMError("No model is configured")
        for index, client in enumerate(self._clients):
            if time.monotonic() < self._resting_until.get(index, 0):
                failure = RateLimited(self._resting_until[index] - time.monotonic())
                continue
            try:
                return await client.complete_json(request)
            except RateLimited as exc:
                self._resting_until[index] = time.monotonic() + exc.retry_after_seconds
                failure = exc
            except LLMError as exc:
                failure = exc
        raise failure
