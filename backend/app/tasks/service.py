from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from app.audit import service as audit
from app.contracts.models import UserTask, UserTaskRequest
from app.core.db import Connection
from app.core.errors import Problem
from app.mandate.service import load_mandate
from app.registry.service import load_merchant


def _task(row: dict[str, Any]) -> UserTask:
    return UserTask(
        id=row["id"],
        user_id=row["user_id"],
        mandate_id=row["mandate_id"],
        merchant_id=row["merchant_id"],
        category=row["category"],
        original_text=row["original_text"],
        items=row["items"],
        confirmed_at=row["confirmed_at"],
    )


def load_task(conn: Connection, task_id: UUID) -> UserTask | None:
    row = conn.execute("SELECT * FROM agentshield.user_tasks WHERE id = %s", (task_id,)).fetchone()
    return _task(row) if row else None


def create_task(conn: Connection, user_id: UUID, request: UserTaskRequest) -> UserTask:
    """Accept only what the user can own and the registry can confirm."""
    mandate = load_mandate(conn, request.mandate_id)
    if mandate is None or mandate.user_id != user_id:
        raise Problem(404, "NOT_FOUND", "Không tìm thấy giấy ủy quyền.")
    merchant = load_merchant(conn, request.merchant_id)
    if merchant is None or not merchant.active or merchant.category != request.category:
        raise Problem(422, "UNKNOWN_MERCHANT", "Cửa hàng này chưa được đăng ký.")
    known = {item.product_ref for item in merchant.catalog}
    if any(item.product_ref not in known for item in request.items):
        raise Problem(422, "UNKNOWN_ITEM", "Có món không nằm trong danh mục của cửa hàng.")
    task_id, now = uuid4(), datetime.now(UTC)
    conn.execute(
        "INSERT INTO agentshield.user_tasks (id, user_id, mandate_id, merchant_id, category, "
        "original_text, items, confirmed_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            task_id,
            user_id,
            request.mandate_id,
            request.merchant_id,
            request.category,
            request.original_text,
            Jsonb([item.model_dump() for item in request.items]),
            now,
        ),
    )
    audit.append(
        conn,
        user_id=user_id,
        actor="user",
        event="TASK_CONFIRMED",
        resource_id=task_id,
        data={"merchant": merchant.display_name, "items": len(request.items)},
    )
    task = load_task(conn, task_id)
    assert task is not None
    return task
