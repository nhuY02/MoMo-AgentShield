from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.contracts.models import (
    CheckerResult,
    DecisionDetail,
    DecisionList,
    DecisionSummary,
    Latency,
    SignedPaymentIntent,
    Violation,
)
from app.core.db import Connection
from app.core.errors import Problem

_SELECT = (
    "SELECT d.*, m.display_name AS merchant_name, t.original_text, o.status AS offer_status, "
    "o.expires_at AS offer_expires_at, (o.payload->>'total_vnd')::bigint AS total_vnd "
    "FROM agentshield.decisions d "
    "LEFT JOIN agentshield.merchants m ON m.id = d.merchant_id "
    "LEFT JOIN agentshield.user_tasks t ON t.id = d.task_id "
    "LEFT JOIN agentshield.offers o ON o.id = d.offer_id "
)


def _summary(row: dict[str, Any]) -> DecisionSummary:
    status = row["offer_status"]
    if status == "PENDING" and row["offer_expires_at"] <= datetime.now(UTC):
        status = "EXPIRED"
    return DecisionSummary(
        id=row["id"],
        created_at=row["created_at"],
        merchant_id=row["merchant_id"],
        merchant_display_name=row["merchant_name"],
        original_text=row["original_text"],
        rule_level=row["rule_level"],
        llm_level=row["llm_level"],
        final_level=row["final_level"],
        offer_id=row["offer_id"],
        offer_status=status,
        total_vnd=row["total_vnd"],
        claimed_total_vnd=row["signed_intent"]["intent"].get("claimed_total_vnd"),
    )


def recent(conn: Connection, user_id: UUID, limit: int) -> DecisionList:
    rows = conn.execute(
        _SELECT + "WHERE d.user_id = %s ORDER BY d.created_at DESC LIMIT %s", (user_id, limit)
    ).fetchall()
    return DecisionList(decisions=[_summary(row) for row in rows])


def _load(conn: Connection, user_id: UUID, decision_id: UUID) -> dict[str, Any]:
    row = conn.execute(
        _SELECT + "WHERE d.id = %s AND d.user_id = %s", (decision_id, user_id)
    ).fetchone()
    if row is None:
        raise Problem(404, "NOT_FOUND", "Không tìm thấy kết quả kiểm tra này.")
    return row


def detail(conn: Connection, user_id: UUID, decision_id: UUID) -> DecisionDetail:
    row = _load(conn, user_id, decision_id)
    return DecisionDetail(
        summary=_summary(row),
        violations=[Violation.model_validate(item) for item in row["violations"]],
        checker=CheckerResult.model_validate(row["checker"]),
        latency=Latency.model_validate(row["latency"]),
        assistant_message=row["assistant_message"],
    )


def signed_intent(conn: Connection, user_id: UUID, decision_id: UUID) -> SignedPaymentIntent:
    return SignedPaymentIntent.model_validate(_load(conn, user_id, decision_id)["signed_intent"])
