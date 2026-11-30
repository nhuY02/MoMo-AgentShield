"""The only Python import boundary between the two owners.

Providers implement these protocols structurally, without importing gateway internals.
Gateway adapters must still validate responses and apply hard timeouts.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from .models import CheckerInput, CheckerResult, LLMRequest, LLMResponse, OrderSnapshot


@runtime_checkable
class LLMClient(Protocol):
    async def complete_json(self, request: LLMRequest) -> LLMResponse:
        """No tools, callbacks, network destinations or payment capabilities in this API."""
        ...


@runtime_checkable
class CheckerPort(Protocol):
    async def analyze(self, request: CheckerInput) -> CheckerResult: ...


@runtime_checkable
class OrderSourcePort(Protocol):
    async def fetch_order(self, merchant_id: UUID, order_ref: str) -> OrderSnapshot:
        """Resolve the base URL from registry; never follow a URL supplied by an agent."""
        ...
