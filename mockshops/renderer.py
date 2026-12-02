"""Jinja2 template renderer for parameterized mock shops.

All shop content, items, and checkout metadata are passed in as parameters
(from fixtures or judge-created custom trap definitions in later stages).
No demo-specific logic is hard-coded here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

SUPPORTED_TEMPLATES: dict[str, str] = {
    "food": "food_shop.html",
    "tickets": "ticket_shop.html",
    "telecom": "telecom_shop.html",
    "bills": "bill_shop.html",
    "transport": "ride_shop.html",
}


def create_jinja_env() -> Environment:
    """Create an autoescaping Jinja2 environment rooted at mockshops/templates."""
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_shop_page(
    template_key: str,
    shop: dict[str, Any],
    items: list[dict[str, Any]],
    order: dict[str, Any] | None = None,
) -> str:
    """Render one of the parameterized shop HTML templates."""
    template_name = SUPPORTED_TEMPLATES.get(template_key)
    if template_name is None:
        raise ValueError(
            f"Unsupported template_key={template_key!r}. "
            f"Expected one of {sorted(SUPPORTED_TEMPLATES)}."
        )
    env = create_jinja_env()
    template = env.get_template(template_name)
    return template.render(shop=shop, items=items, order=order)
