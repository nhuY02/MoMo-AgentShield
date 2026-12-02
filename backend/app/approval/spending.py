"""Cumulative spending, counted by calendar day in the wallet's own time zone."""

from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.core.db import Connection


def spent_today(conn: Connection, user_id: UUID, now: datetime, zone: ZoneInfo) -> int:
    start = now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    row = conn.execute(
        "SELECT COALESCE(sum(total_vnd), 0)::bigint AS total FROM agentshield.spend_ledger "
        "WHERE user_id = %s AND executed_at >= %s AND executed_at < %s",
        (user_id, start, start + timedelta(days=1)),
    ).fetchone()
    return int(row["total"])
