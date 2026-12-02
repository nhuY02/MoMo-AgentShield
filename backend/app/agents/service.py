"""Agent records, their mode and the behaviour statistics the rules use."""

import secrets
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from app.contracts.models import Agent, AgentMode
from app.core.db import Connection
from app.core.security import b64url_encode

from .keys import key_id_of, public_key_of


def _agent(row: dict[str, Any]) -> Agent:
    return Agent(
        id=row["id"],
        user_id=row["user_id"],
        display_name=row["display_name"],
        key_id=row["key_id"],
        public_key=b64url_encode(bytes(row["public_key"])),
        mode=row["mode"],
    )


def load_agent(conn: Connection, agent_id: UUID) -> Agent | None:
    row = conn.execute("SELECT * FROM agentshield.agents WHERE id = %s", (agent_id,)).fetchone()
    return _agent(row) if row else None


def list_agents(conn: Connection, user_id: UUID) -> list[Agent]:
    rows = conn.execute(
        "SELECT * FROM agentshield.agents WHERE user_id = %s ORDER BY display_name", (user_id,)
    ).fetchall()
    return [_agent(row) for row in rows]


def create_agent(conn: Connection, user_id: UUID, display_name: str) -> Agent:
    """A server-side agent with its own key pair. The seed never leaves the server."""
    seed, agent_id = secrets.token_bytes(32), uuid4()
    public_key = public_key_of(seed)
    conn.execute(
        "INSERT INTO agentshield.agents (id, user_id, display_name, key_id, public_key) "
        "VALUES (%s, %s, %s, %s, %s)",
        (agent_id, user_id, display_name, key_id_of(public_key), public_key),
    )
    conn.execute(
        "INSERT INTO agentshield.assistant_keys (agent_id, private_seed) VALUES (%s, %s)",
        (agent_id, seed),
    )
    agent = load_agent(conn, agent_id)
    assert agent is not None
    return agent


def load_seed(conn: Connection, agent_id: UUID) -> bytes:
    row = conn.execute(
        "SELECT private_seed FROM agentshield.assistant_keys WHERE agent_id = %s", (agent_id,)
    ).fetchone()
    if row is None:
        raise LookupError("This agent does not run on the server")
    return bytes(row["private_seed"])


def set_mode(conn: Connection, agent_id: UUID, user_id: UUID, mode: AgentMode) -> Agent | None:
    row = conn.execute(
        "UPDATE agentshield.agents SET mode = %s WHERE id = %s AND user_id = %s RETURNING *",
        (mode.value, agent_id, user_id),
    ).fetchone()
    return _agent(row) if row else None


def recent_intents(conn: Connection, agent_id: UUID, since: datetime) -> int:
    row = conn.execute(
        "SELECT count(*) AS n FROM agentshield.decisions WHERE agent_id = %s AND created_at >= %s",
        (agent_id, since),
    ).fetchone()
    return row["n"]


def consecutive_rejections(conn: Connection, agent_id: UUID, limit: int) -> int:
    """Blocked in a row, newest first. Forged or replayed requests carry no agent_id."""
    rows = conn.execute(
        "SELECT final_level FROM agentshield.decisions WHERE agent_id = %s "
        "ORDER BY created_at DESC LIMIT %s",
        (agent_id, limit),
    ).fetchall()
    count = 0
    for row in rows:
        if row["final_level"] != "RED":
            break
        count += 1
    return count


def window_start(now: datetime, seconds: int) -> datetime:
    return now - timedelta(seconds=seconds)
