import os

import pytest
from app.core.migrate import migrate


@pytest.fixture(scope="session")
def postgres_url() -> str:
    value = os.getenv("AGENTSHIELD_TEST_DATABASE_URL")
    if not value:
        if os.getenv("AGENTSHIELD_REQUIRE_POSTGRES") == "1":
            pytest.fail("AGENTSHIELD_TEST_DATABASE_URL is required; DB tests cannot be skipped")
        pytest.skip("Set AGENTSHIELD_TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    migrate(value)
    return value
