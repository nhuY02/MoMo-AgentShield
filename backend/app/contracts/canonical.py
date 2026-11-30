"""Version-one signing format shared with agent adapters.

UTF-8, sorted keys, compact JSON, unescaped Unicode, explicit nulls, no floats/NaN.
Models serialize UUIDs and aware datetimes with Pydantic's JSON representation.
Do not normalize Unicode after signing. Domain separation prevents cross-type reuse.
"""

import json
from typing import Literal

from .models import Contract


def canonical_json(value: Contract) -> bytes:
    return json.dumps(
        value.model_dump(mode="json", exclude_none=False),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def signing_bytes(purpose: Literal["intent", "offer"], value: Contract) -> bytes:
    if purpose not in ("intent", "offer"):
        raise ValueError("Unknown signing purpose")
    return f"agentshield:{purpose}:v1\n".encode("ascii") + canonical_json(value)
