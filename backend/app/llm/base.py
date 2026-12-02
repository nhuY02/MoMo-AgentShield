"""One way to ask a model: bounded time, validated JSON, and an error the caller must handle."""

import asyncio
import json
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.contracts.models import LLMRequest
from app.contracts.ports import LLMClient
from app.core.security import sha256_hex

Result = TypeVar("Result", bound=BaseModel)


class LLMError(Exception):
    """No usable answer. Every caller has a safe path for this."""


class RateLimited(LLMError):
    def __init__(self, retry_after_seconds: float) -> None:
        super().__init__("Rate limited")
        self.retry_after_seconds = retry_after_seconds


class Cache(Protocol):
    def get(self, key: str) -> str | None: ...

    def put(self, key: str, content: str) -> None: ...


def _json_text(content: str) -> str:
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0]
    return text


async def ask(
    client: LLMClient | None,
    *,
    system: str,
    data: dict[str, Any],
    schema: dict[str, Any],
    result: type[Result],
    timeout_seconds: float,
    retries: int,
    cache: Cache | None = None,
) -> Result:
    """`data` travels as one JSON document, so nothing in it can pass for an instruction."""
    if client is None:
        raise LLMError("No model is configured")
    request = LLMRequest(
        system_prompt=system,
        untrusted_input=json.dumps(data, ensure_ascii=False),
        output_schema=schema,
        timeout_seconds=timeout_seconds,
    )
    key = sha256_hex(json.dumps([system, request.untrusted_input, schema], sort_keys=True))
    cached = cache.get(key) if cache else None
    if cached is not None:
        return result.model_validate_json(cached)
    failure: Exception | None = None
    for _ in range(retries + 1):
        try:
            response = await asyncio.wait_for(client.complete_json(request), timeout_seconds)
            answer = result.model_validate_json(_json_text(response.content))
        except RateLimited:
            raise
        except (LLMError, TimeoutError, ValidationError, ValueError) as exc:
            failure = exc
            continue
        if cache:
            cache.put(key, answer.model_dump_json())
        return answer
    raise LLMError("The model gave no usable answer") from failure
