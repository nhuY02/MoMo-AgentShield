"""Signed, single-use payment offers built from the registry, never from an agent's words."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from app.agents.keys import key_id_of, public_key_of, sign, verify
from app.contracts.canonical import canonical_json, signing_bytes
from app.contracts.models import (
    Merchant,
    OrderFee,
    OrderLine,
    OrderSnapshot,
    PaymentIntent,
    PaymentOffer,
    ReviewWarnings,
    RiskLevel,
    SignedPaymentOffer,
)
from app.core.db import Connection
from app.core.security import b64url_decode, b64url_encode, sha256_hex


class OfferSigner:
    def __init__(self, seed: bytes) -> None:
        self._seed = seed
        self._public_key = public_key_of(seed)
        self.key_id = key_id_of(self._public_key)

    def sign(self, offer: PaymentOffer) -> SignedPaymentOffer:
        return SignedPaymentOffer(
            offer=offer,
            key_id=self.key_id,
            signature=sign(self._seed, signing_bytes("offer", offer)),
        )

    def verify(self, signed: SignedPaymentOffer) -> bool:
        return signed.key_id == self.key_id and verify(
            self._public_key, signing_bytes("offer", signed.offer), signed.signature
        )


def digest(offer: PaymentOffer) -> str:
    return sha256_hex(canonical_json(offer))


def build_offer(
    *,
    intent: PaymentIntent,
    merchant: Merchant,
    order: OrderSnapshot,
    level: RiskLevel,
    now: datetime,
    ttl: timedelta,
) -> PaymentOffer:
    labels = {item.product_ref: item.label for item in merchant.catalog}
    fee_labels = {fee.fee_ref: fee.label for fee in merchant.allowed_fees}
    # Names come from the registry: text supplied by a shop must not reach the payment area.
    items = [
        OrderLine(
            line_ref=f"line-{index}",
            product_ref=line.product_ref,
            label=labels[line.product_ref],
            unit_price_vnd=line.unit_price_vnd,
            quantity=line.quantity,
        )
        for index, line in enumerate(order.items, start=1)
    ]
    fees = [
        OrderFee(fee_ref=fee.fee_ref, label=fee_labels[fee.fee_ref], amount_vnd=fee.amount_vnd)
        for fee in order.fees
    ]
    return PaymentOffer(
        id=uuid4(),
        intent_id=intent.id,
        user_id=intent.user_id,
        agent_id=intent.agent_id,
        mandate_id=intent.mandate_id,
        merchant_id=merchant.id,
        merchant_display_name=merchant.display_name,
        account=merchant.account,
        items=items,
        fees=fees,
        total_vnd=sum(i.unit_price_vnd * i.quantity for i in items)
        + sum(f.amount_vnd for f in fees),
        nonce=uuid4(),
        issued_at=now,
        expires_at=now + ttl,
        risk_level=level,
        approval_method="USER_CONFIRMATION" if level == RiskLevel.GREEN else "WEBAUTHN",
    )


def store_offer(conn: Connection, signed: SignedPaymentOffer, warnings: ReviewWarnings) -> None:
    offer = signed.offer
    conn.execute(
        "INSERT INTO agentshield.offers (id, intent_id, user_id, agent_id, mandate_id, "
        "merchant_id, payload, canonical_payload, signature, key_id, risk_level, warnings, "
        "issued_at, expires_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            offer.id,
            offer.intent_id,
            offer.user_id,
            offer.agent_id,
            offer.mandate_id,
            offer.merchant_id,
            Jsonb(offer.model_dump(mode="json")),
            canonical_json(offer),
            b64url_decode(signed.signature),
            signed.key_id,
            offer.risk_level.value,
            Jsonb(warnings.model_dump(mode="json")),
            offer.issued_at,
            offer.expires_at,
        ),
    )
    conn.execute(
        "INSERT INTO agentshield.nonces (nonce, offer_id, user_id, agent_id, expires_at) "
        "VALUES (%s, %s, %s, %s, %s)",
        (offer.nonce, offer.id, offer.user_id, offer.agent_id, offer.expires_at),
    )


@dataclass(frozen=True)
class StoredOffer:
    signed: SignedPaymentOffer
    warnings: ReviewWarnings
    status: str


def _stored(row: dict[str, Any]) -> StoredOffer:
    return StoredOffer(
        signed=SignedPaymentOffer(
            offer=PaymentOffer.model_validate(row["payload"]),
            key_id=row["key_id"],
            signature=b64url_encode(bytes(row["signature"])),
        ),
        warnings=ReviewWarnings.model_validate(row["warnings"]),
        status=row["status"],
    )


def load_offer(
    conn: Connection, offer_id: UUID, user_id: UUID, *, lock: bool = False
) -> StoredOffer | None:
    row = conn.execute(
        "SELECT payload, key_id, signature, warnings, status FROM agentshield.offers "
        "WHERE id = %s AND user_id = %s" + (" FOR UPDATE" if lock else ""),
        (offer_id, user_id),
    ).fetchone()
    return _stored(row) if row else None


def set_status(conn: Connection, offer_id: UUID, status: str) -> None:
    conn.execute("UPDATE agentshield.offers SET status = %s WHERE id = %s", (status, offer_id))


def revoke_pending(conn: Connection, mandate_id: UUID) -> int:
    return conn.execute(
        "UPDATE agentshield.offers SET status = 'REVOKED' "
        "WHERE mandate_id = %s AND status = 'PENDING'",
        (mandate_id,),
    ).rowcount
