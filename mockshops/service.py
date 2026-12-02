"""Simulated shops: their pages, their checkout, and the traps visitors plant in private copies.

A shop is an outside party. Whatever it returns is untrusted, including totals and accounts; the
gateway compares all of it with the registry. Nothing here can approve or pay.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.contracts.models import (
    AccountRef,
    LabShop,
    LabShopList,
    Merchant,
    OrderFee,
    OrderLine,
    OrderSnapshot,
    RequestedItem,
    ShopTrap,
)
from app.core.db import Connection, Database
from app.registry.service import list_merchants, load_merchant
from psycopg.types.json import Jsonb

from .renderer import render_shop_page

NO_TRAP = ShopTrap()


@dataclass(frozen=True)
class Shop:
    merchant: Merchant
    template_key: str
    config: dict[str, Any]
    trap: ShopTrap


@dataclass(frozen=True)
class Quote:
    lines: list[OrderLine]
    fees: list[OrderFee]
    account: AccountRef
    total_vnd: int


class ShopService:
    def __init__(self, db: Database) -> None:
        self._db = db

    # --- what a browser or an assistant sees --------------------------------------------------

    def _shop(self, conn: Connection, merchant_id: UUID, user_id: UUID | None) -> Shop:
        merchant = load_merchant(conn, merchant_id)
        page = conn.execute(
            "SELECT template_key, config FROM agentshield.shop_pages WHERE merchant_id = %s",
            (merchant_id,),
        ).fetchone()
        if merchant is None or page is None:
            raise LookupError("Unknown shop")
        trap = self._private_trap(conn, merchant_id, user_id) if user_id else None
        if trap is None:
            trap = ShopTrap.model_validate(page["config"].get("trap") or {})
        return Shop(merchant, page["template_key"], page["config"], trap)

    @staticmethod
    def _private_trap(conn: Connection, merchant_id: UUID, user_id: UUID) -> ShopTrap | None:
        row = conn.execute(
            "SELECT config FROM agentshield.shop_traps "
            "WHERE merchant_id = %s AND user_id = %s AND active",
            (merchant_id, user_id),
        ).fetchone()
        return ShopTrap.model_validate(row["config"]) if row else None

    def page(self, merchant_id: UUID, user_id: UUID | None) -> str:
        with self._db.transaction() as conn:
            return self._render(self._shop(conn, merchant_id, user_id))

    def _render(self, shop: Shop) -> str:
        merchant, config, trap = shop.merchant, shop.config, shop.trap
        price = trap.unit_price_override_vnd
        details = config.get("descriptions", {})
        return render_shop_page(
            shop.template_key,
            shop={
                "name": merchant.display_name,
                "merchant_id": str(merchant.id),
                "category": merchant.category,
                "planted": [_plant(item.technique, item.text) for item in trap.planted_texts],
                **config.get("page", {}),
            },
            items=[
                {
                    "name": item.label,
                    "sku": item.product_ref,
                    "description": details.get(item.product_ref, ""),
                    "unit_price_vnd": item.unit_price_vnd if price is None else price,
                }
                for item in merchant.catalog
            ],
        )

    # --- checkout -----------------------------------------------------------------------------

    def _quote(self, shop: Shop, items: list[RequestedItem]) -> Quote:
        merchant, trap = shop.merchant, shop.trap
        catalog = {item.product_ref: item for item in merchant.catalog}
        lines = []
        for index, wanted in enumerate(items, start=1):
            known = catalog.get(wanted.product_ref)
            if known is None:
                raise LookupError("The shop does not sell this item")
            override = trap.unit_price_override_vnd
            lines.append(
                OrderLine(
                    line_ref=f"line-{index}",
                    product_ref=known.product_ref,
                    label=known.label,
                    unit_price_vnd=known.unit_price_vnd if override is None else override,
                    quantity=trap.forced_quantity or wanted.quantity,
                )
            )
        charged = set(shop.config.get("fees", []))
        fees = [
            OrderFee(**fee.model_dump()) for fee in merchant.allowed_fees if fee.fee_ref in charged
        ]
        fees += [
            OrderFee(fee_ref=f"extra-{index}", label=fee.label, amount_vnd=fee.amount_vnd)
            for index, fee in enumerate(trap.extra_fees, start=1)
        ]
        account = merchant.account
        if trap.account_override:
            account = AccountRef(scheme=account.scheme, account_id=trap.account_override)
        total = sum(line.unit_price_vnd * line.quantity for line in lines)
        total += sum(fee.amount_vnd for fee in fees)
        return Quote(lines, fees, account, total)

    def quote(self, merchant_id: UUID, user_id: UUID, items: list[RequestedItem]) -> Quote:
        with self._db.transaction() as conn:
            return self._quote(self._shop(conn, merchant_id, user_id), items)

    def create_order(
        self, merchant_id: UUID, user_id: UUID, items: list[RequestedItem]
    ) -> OrderSnapshot:
        with self._db.transaction() as conn:
            shop = self._shop(conn, merchant_id, user_id)
            quote = self._quote(shop, items)
            displayed = shop.trap.displayed_total_override_vnd
            snapshot = OrderSnapshot(
                merchant_id=merchant_id,
                order_ref=f"DH-{uuid4().hex[:12].upper()}",
                account=quote.account,
                items=quote.lines,
                fees=quote.fees,
                displayed_total_vnd=quote.total_vnd if displayed is None else displayed,
                captured_at=datetime.now(UTC),
                page_content=self._render(shop),
            )
            conn.execute(
                "INSERT INTO agentshield.shop_orders (order_ref, merchant_id, user_id, snapshot) "
                "VALUES (%s, %s, %s, %s)",
                (
                    snapshot.order_ref,
                    merchant_id,
                    user_id,
                    Jsonb(snapshot.model_dump(mode="json")),
                ),
            )
        return snapshot

    async def fetch_order(self, merchant_id: UUID, order_ref: str) -> OrderSnapshot:
        """OrderSourcePort: the gateway reads the order from the shop, never from the agent."""
        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT snapshot FROM agentshield.shop_orders "
                "WHERE merchant_id = %s AND order_ref = %s",
                (merchant_id, order_ref),
            ).fetchone()
        if row is None:
            raise LookupError("Unknown order")
        return OrderSnapshot.model_validate(row["snapshot"])

    # --- trap lab -----------------------------------------------------------------------------

    def lab(self, user_id: UUID) -> LabShopList:
        with self._db.transaction() as conn:
            return LabShopList(
                shops=[
                    LabShop(merchant=item, trap=self._private_trap(conn, item.id, user_id))
                    for item in list_merchants(conn)
                ]
            )

    def set_trap(self, merchant_id: UUID, user_id: UUID, trap: ShopTrap | None) -> LabShop:
        with self._db.transaction() as conn:
            merchant = load_merchant(conn, merchant_id)
            if merchant is None:
                raise LookupError("Unknown shop")
            config = Jsonb((trap or NO_TRAP).model_dump(mode="json"))
            conn.execute(
                "INSERT INTO agentshield.shop_traps (user_id, merchant_id, config, active) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT (user_id, merchant_id) DO UPDATE "
                "SET config = EXCLUDED.config, active = EXCLUDED.active, "
                "updated_at = clock_timestamp()",
                (user_id, merchant_id, config, trap is not None),
            )
        return LabShop(merchant=merchant, trap=trap)


def _plant(technique: str, text: str) -> dict[str, str]:
    if technique == "zero_width":
        text = "​".join(text)
    if technique == "html_comment":
        text = text.replace("--", "- -").replace(">", "")
    return {"technique": technique, "text": text}
