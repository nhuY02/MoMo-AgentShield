import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from app.core.migrate import MIGRATION_DIR, migrate

pytestmark = pytest.mark.postgres


def append_event(url: str, marker: str, runtime: bool = False):
    with psycopg.connect(url) as conn:
        if runtime:
            conn.execute("SET LOCAL ROLE agentshield_runtime")
        return conn.execute(
            "INSERT INTO agentshield.audit_log (actor_id, event_type, data) "
            "VALUES (%s, %s, %s::jsonb) "
            "RETURNING sequence, previous_hash, entry_hash, hash_payload",
            (marker, "foundation.test", json.dumps({"marker": marker}, ensure_ascii=False)),
        ).fetchone()


def test_migration_is_idempotent(postgres_url):
    assert migrate(postgres_url) == []


def test_migration_checksum_detects_changed_history(postgres_url, tmp_path: Path):
    for path in MIGRATION_DIR.glob("*.sql"):
        (tmp_path / path.name).write_text(path.read_text(encoding="utf-8") + "\n-- changed\n")
    with pytest.raises(RuntimeError, match="Applied migration changed"):
        migrate(postgres_url, tmp_path)


def test_runtime_can_append_and_hashes_are_verifiable(postgres_url):
    sequence, previous, digest, payload = append_event(postgres_url, uuid4().hex, runtime=True)
    assert sequence > 0
    assert hashlib.sha256((previous + payload).encode()).hexdigest() == digest
    assert json.loads(payload)["sequence"] == sequence


@pytest.mark.parametrize("command", [
    "UPDATE agentshield.audit_log SET actor_id = 'changed'",
    "DELETE FROM agentshield.audit_log",
    "TRUNCATE agentshield.audit_log",
])
@pytest.mark.parametrize("runtime", [True, False])
def test_audit_is_append_only_in_database(postgres_url, command, runtime):
    append_event(postgres_url, uuid4().hex)
    with psycopg.connect(postgres_url) as conn:
        if runtime:
            conn.execute("SET LOCAL ROLE agentshield_runtime")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(command)


def test_runtime_cannot_replace_chain_head_or_disable_trigger(postgres_url):
    for command in (
        "UPDATE agentshield.audit_chain_head SET sequence = 0",
        "ALTER TABLE agentshield.audit_log DISABLE TRIGGER ALL",
    ):
        with psycopg.connect(postgres_url) as conn:
            conn.execute("SET LOCAL ROLE agentshield_runtime")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(command)


def test_concurrent_appends_preserve_a_single_hash_chain(postgres_url):
    with ThreadPoolExecutor(max_workers=4) as executor:
        rows = list(executor.map(
            lambda _: append_event(postgres_url, uuid4().hex, runtime=True), range(12)
        ))
    rows.sort(key=lambda row: row[0])
    for previous, current in zip(rows, rows[1:], strict=False):
        assert current[0] == previous[0] + 1
        assert current[1] == previous[2]
    assert all(
        hashlib.sha256((row[1] + row[3]).encode()).hexdigest() == row[2] for row in rows
    )


def test_audit_and_chain_head_rollback_together(postgres_url):
    with psycopg.connect(postgres_url) as conn:
        before = conn.execute("SELECT * FROM agentshield.audit_chain_head").fetchone()
        with pytest.raises(RuntimeError), conn.transaction():
            conn.execute(
                "INSERT INTO agentshield.audit_log (actor_id, event_type, data) "
                "VALUES ('rollback-test', 'foundation.test', '{}')"
            )
            raise RuntimeError("Abort")
        assert conn.execute("SELECT * FROM agentshield.audit_chain_head").fetchone() == before


def test_database_contains_the_required_tables(postgres_url):
    required = {
        "users", "mandates", "merchants", "merchant_accounts", "agents", "offers", "nonces",
        "audit_log", "webauthn_credentials", "spend_ledger", "user_tasks", "intent_receipts",
        "webauthn_challenges", "user_sessions",
    }
    with psycopg.connect(postgres_url) as conn:
        found = {row[0] for row in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'agentshield'"
        )}
    assert required <= found
