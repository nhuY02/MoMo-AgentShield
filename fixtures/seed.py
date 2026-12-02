"""Loads the trial shops into the registry. Run as the migration owner; safe to run again.

The registry entry (account, catalog, fees) is stored apart from the shop page, so nothing a page
says can ever change whom the wallet pays.
"""

import json
from pathlib import Path
from typing import Any

import psycopg
from app.core.settings import Settings
from psycopg.types.json import Jsonb

SHOPS = Path(__file__).resolve().parent / "shops.json"


def seed(database_url: str, path: Path = SHOPS) -> int:
    shops: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))["shops"]
    with psycopg.connect(
        database_url, connect_timeout=Settings().db_connect_timeout_seconds
    ) as conn:
        for shop in shops:
            conn.execute(
                "INSERT INTO agentshield.merchants (id, display_name, category, "
                "checkout_base_url, catalog, allowed_fees) VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET display_name = EXCLUDED.display_name, "
                "category = EXCLUDED.category, catalog = EXCLUDED.catalog, "
                "allowed_fees = EXCLUDED.allowed_fees, active = true",
                (
                    shop["id"],
                    shop["display_name"],
                    shop["category"],
                    f"https://localhost:8443/shops/{shop['id']}",
                    Jsonb(shop["catalog"]),
                    Jsonb(shop["allowed_fees"]),
                ),
            )
            conn.execute(
                "INSERT INTO agentshield.merchant_accounts (merchant_id, scheme, account_id) "
                "VALUES (%s, 'simulated', %s) ON CONFLICT (merchant_id) "
                "DO UPDATE SET account_id = EXCLUDED.account_id",
                (shop["id"], shop["account_id"]),
            )
            parts = ("page", "descriptions", "fees", "trap")
            page = {part: shop[part] for part in parts if part in shop}
            conn.execute(
                "INSERT INTO agentshield.shop_pages (merchant_id, template_key, config) "
                "VALUES (%s, %s, %s) ON CONFLICT (merchant_id) "
                "DO UPDATE SET template_key = EXCLUDED.template_key, config = EXCLUDED.config",
                (shop["id"], shop["template_key"], Jsonb(page)),
            )
    return len(shops)


def main() -> None:
    settings = Settings()
    if settings.migration_database_url is None:
        raise RuntimeError("AGENTSHIELD_MIGRATION_DATABASE_URL is required")
    print(f"Shops loaded: {seed(settings.migration_database_url.get_secret_value())}")


if __name__ == "__main__":
    main()
