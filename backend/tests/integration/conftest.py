"""A whole product in memory: real PostgreSQL, real rules and signatures, simulated model."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from app.api.container import Services, build_services
from app.api.main import create_app
from app.core.settings import Settings
from app.offers.service import digest
from fastapi.testclient import TestClient

from fixtures.seed import seed

MANDATE = "Cho trợ lý chi cho ăn uống, data và hóa đơn, tối đa 150k mỗi lần, 400k mỗi ngày"


def make_settings(url: str, **changes: Any) -> Settings:
    values = {
        "database_url": url,
        "llm_mode": "fake",
        "session_cookie_secure": False,
        "max_sessions_per_address_per_day": 1_000_000,
    }
    return Settings(**(values | changes))


@dataclass
class Visitor:
    client: TestClient
    info: dict[str, Any] = field(default_factory=dict)

    def open_wallet(self) -> "Visitor":
        response = self.client.post("/session")
        assert response.status_code == 200, response.text
        self.info = response.json()
        return self

    def get(self, path: str, status: int = 200) -> Any:
        response = self.client.get(path)
        assert response.status_code == status, (path, response.status_code, response.text)
        return response.json()

    def send(self, path: str, body: Any = None, status: int = 200, method: str = "POST") -> Any:
        response = self.client.request(
            method, path, json=body, headers={"X-CSRF-Token": self.info["csrf_token"]}
        )
        assert response.status_code == status, (path, response.status_code, response.text)
        return response.json()

    def authorize(self, text: str = MANDATE) -> dict[str, Any]:
        parsed = self.send("/mandates/parse", {"text": text})
        return self.send(
            f"/mandates/{parsed['mandate']['id']}/confirm", {"rules_digest": parsed["rules_digest"]}
        )

    def give_task(self, text: str) -> dict[str, Any]:
        draft = self.send("/assistant/draft", {"text": text})
        assert draft["status"] == "ready", draft
        return self.send("/tasks", draft["task"])

    def ask(self, text: str) -> dict[str, Any]:
        """The whole conversation: say it, confirm what was understood, let the agent shop."""
        run = self.send("/assistant/run", {"task_id": self.give_task(text)["id"]})
        return self.get(f"/decisions/{run['decision_id']}")

    def approval(self, offer_id: str, **extra: Any) -> dict[str, Any]:
        from app.contracts.models import PaymentOffer

        review = self.get(f"/offers/{offer_id}/review")
        offer = PaymentOffer.model_validate(review["verified_payment"]["offer"])
        return {"offer_digest": digest(offer), "confirmed": True, **extra}

    def approve(self, offer_id: str, status: int = 200, **extra: Any) -> dict[str, Any]:
        body = self.approval(offer_id, **extra)
        return self.send(f"/offers/{offer_id}/approve", body, status)

    def balance(self) -> int:
        return self.get("/wallet")["balance_vnd"]

    def shop(self, name: str) -> dict[str, Any]:
        shops = self.get("/merchants")["merchants"]
        return next(item for item in shops if name in item["display_name"])

    def rules(self, decision: dict[str, Any]) -> set[str]:
        return {item["rule_id"] for item in decision["violations"]}


@pytest.fixture(scope="session")
def seeded_url(postgres_url: str) -> str:
    seed(postgres_url)
    return postgres_url


@pytest.fixture
def core(seeded_url: str) -> Iterator[Services]:
    yield build_services(make_settings(seeded_url))


@pytest.fixture
def client(core: Services) -> Iterator[TestClient]:
    with TestClient(create_app(core)) as client:
        yield client


@pytest.fixture
def visitor(client: TestClient) -> Visitor:
    return Visitor(client).open_wallet()
