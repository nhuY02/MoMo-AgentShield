"""Append-only log. PostgreSQL assigns the sequence and links every hash to the one before."""

import hashlib
import json
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from app.contracts.models import AuditEvent, AuditPage, AuditVerification
from app.core.db import Connection

GATEWAY = "agentshield-gateway"


def append(
    conn: Connection,
    *,
    user_id: UUID | None,
    actor: str,
    event: str,
    resource_id: UUID | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO agentshield.audit_log (actor_id, event_type, user_id, resource_id, data) "
        "VALUES (%s, %s, %s, %s, %s)",
        (actor, event, user_id, resource_id, Jsonb(data or {})),
    )


def page(
    conn: Connection, user_id: UUID, *, after: int, limit: int, newest: bool = False
) -> AuditPage:
    order = "DESC" if newest else "ASC"
    rows = conn.execute(
        "SELECT sequence, id, occurred_at, actor_id, event_type, user_id, resource_id, data, "
        "previous_hash, entry_hash FROM agentshield.audit_log "
        f"WHERE user_id = %s AND sequence > %s ORDER BY sequence {order} LIMIT %s",
        (user_id, after, limit),
    ).fetchall()
    events = [AuditEvent(**row) for row in rows]
    more = len(events) == limit and not newest
    return AuditPage(events=events, next_after=events[-1].sequence if more else None)


def _payload_matches(row: dict[str, Any]) -> bool:
    payload = json.loads(row["hash_payload"])
    same = (
        payload["sequence"] == row["sequence"]
        and payload["id"] == str(row["id"])
        and payload["actor_id"] == row["actor_id"]
        and payload["event_type"] == row["event_type"]
        and payload["data"] == row["data"]
        and payload["resource_id"] == (str(row["resource_id"]) if row["resource_id"] else None)
    )
    if "user_id" in payload:  # Entries written before visitors had their own log lack it.
        same = same and payload["user_id"] == (str(row["user_id"]) if row["user_id"] else None)
    return same


def verify(conn: Connection) -> AuditVerification:
    previous, checked = "0" * 64, 0
    with conn.cursor(name="audit_verify") as cursor:
        cursor.execute(
            "SELECT sequence, id, actor_id, event_type, user_id, resource_id, data, "
            "previous_hash, entry_hash, hash_payload FROM agentshield.audit_log ORDER BY sequence"
        )
        for row in cursor:
            digest = hashlib.sha256((previous + row["hash_payload"]).encode("utf-8")).hexdigest()
            if (
                row["sequence"] != checked + 1
                or row["previous_hash"] != previous
                or row["entry_hash"] != digest
                or not _payload_matches(row)
            ):
                return AuditVerification(
                    intact=False, checked=checked, first_bad_sequence=row["sequence"]
                )
            previous, checked = digest, checked + 1
    return AuditVerification(intact=True, checked=checked)
