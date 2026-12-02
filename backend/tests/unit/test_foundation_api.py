import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest
from app.api.main import create_app
from app.core.settings import Settings
from fastapi.testclient import TestClient
from pydantic import ValidationError


def test_liveness_is_independent_of_database(monkeypatch):
    monkeypatch.delenv("AGENTSHIELD_DATABASE_URL", raising=False)
    with TestClient(create_app()) as client:
        assert client.get("/health/live").json() == {
            "status": "ok", "phase": "1", "simulated": True
        }
        assert client.get("/health/ready").status_code == 503


@pytest.mark.parametrize("method,path", [
    ("get", "/wallet"), ("get", "/audit"), ("get", "/agents"),
    ("get", f"/offers/{uuid4()}/review"),
    ("post", f"/offers/{uuid4()}/approve"),
    ("post", f"/mandates/{uuid4()}/confirm"),
    ("post", f"/mandates/{uuid4()}/revoke"),
])
def test_user_routes_stay_closed_without_a_database(method, path, monkeypatch):
    monkeypatch.delenv("AGENTSHIELD_DATABASE_URL", raising=False)
    with TestClient(create_app()) as client:
        response = getattr(client, method)(path)
        assert response.status_code == 503
        assert response.json()["code"] == "SERVICE_UNAVAILABLE"


def test_checked_in_openapi_matches_the_executable_contract():
    root = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location("export", root / "scripts/export_openapi.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (root / "docs/openapi.yaml").read_text(encoding="utf-8") == module.render()


@pytest.mark.parametrize("change", [
    {"llm_timeout_seconds": 0}, {"offer_ttl_seconds": 0},
    {"webauthn_origin": "http://localhost"},
    {"webauthn_origin": "https://localhost/other"},
    {"daily_timezone": "not/a/timezone"},
])
def test_invalid_security_configuration_fails_at_startup(change):
    with pytest.raises(ValidationError):
        Settings(**change)
