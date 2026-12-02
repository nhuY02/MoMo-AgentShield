"""The trusted merchant registry. The runtime role can only read it."""

from typing import Any
from uuid import UUID

from app.contracts.models import AccountRef, CatalogFee, CatalogItem, Merchant
from app.core.db import Connection

_SELECT = (
    "SELECT m.id, m.display_name, m.category, m.checkout_base_url, m.catalog, m.allowed_fees, "
    "m.active, a.scheme, a.account_id FROM agentshield.merchants m "
    "JOIN agentshield.merchant_accounts a ON a.merchant_id = m.id "
)


def _merchant(row: dict[str, Any]) -> Merchant:
    return Merchant(
        id=row["id"],
        display_name=row["display_name"],
        category=row["category"],
        account=AccountRef(scheme=row["scheme"], account_id=row["account_id"]),
        checkout_base_url=row["checkout_base_url"],
        catalog=[CatalogItem(**item) for item in row["catalog"]],
        allowed_fees=[CatalogFee(**fee) for fee in row["allowed_fees"]],
        active=row["active"],
    )


def load_merchant(conn: Connection, merchant_id: UUID) -> Merchant | None:
    row = conn.execute(_SELECT + "WHERE m.id = %s", (merchant_id,)).fetchone()
    return _merchant(row) if row else None


def list_merchants(conn: Connection) -> list[Merchant]:
    rows = conn.execute(_SELECT + "WHERE m.active ORDER BY m.display_name").fetchall()
    return [_merchant(row) for row in rows]
