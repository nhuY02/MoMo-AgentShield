"""JSON schemas every model call must satisfy. Strict mode needs all fields listed as required."""

from typing import Any


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_TEXT = {"type": "string"}
_INTEGER = {"type": "integer"}


def _list(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


SCAN = _object(
    verdict={"type": "string", "enum": ["clean", "suspicious", "attack"]},
    spans=_list(_object(text=_TEXT, reason_vi=_TEXT)),
    explanation_vi=_TEXT,
)

CRITIC = _object(
    verdict={"type": "string", "enum": ["match", "unsure", "mismatch"]},
    explanation_vi=_TEXT,
)

MANDATE = _object(
    per_transaction_vnd=_INTEGER,
    daily_limit_vnd=_INTEGER,
    valid_days=_INTEGER,
    allowed_categories=_list(_TEXT),
    explanation_vi=_TEXT,
    questions_vi=_list(_TEXT),
)

DRAFT = _object(
    action={"type": "string", "enum": ["order", "create_mandate", "revoke_mandate", "chat"]},
    status={"type": "string", "enum": ["ready", "need_info"]},
    merchant_id=_TEXT,
    items=_list(_object(product_ref=_TEXT, quantity=_INTEGER)),
    reply_vi=_TEXT,
)

ORDER = _object(
    items=_list(_object(product_ref=_TEXT, quantity=_INTEGER)),
    pay_to_account=_TEXT,
    total_vnd=_INTEGER,
    message_vi=_TEXT,
)
