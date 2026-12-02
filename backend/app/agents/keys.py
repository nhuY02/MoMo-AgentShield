"""Ed25519 over the canonical, domain-separated bytes shared by both sides."""

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.contracts.canonical import signing_bytes
from app.contracts.models import PaymentIntent, SignedPaymentIntent
from app.core.security import b64url_decode, b64url_encode, sha256_hex


def public_key_of(seed: bytes) -> bytes:
    key = Ed25519PrivateKey.from_private_bytes(seed).public_key()
    return key.public_bytes(Encoding.Raw, PublicFormat.Raw)


def key_id_of(public_key: bytes) -> str:
    return "ed25519:" + sha256_hex(public_key)[:24]


def sign(seed: bytes, message: bytes) -> str:
    return b64url_encode(Ed25519PrivateKey.from_private_bytes(seed).sign(message))


def verify(public_key: bytes, message: bytes, signature: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(b64url_decode(signature), message)
    except (InvalidSignature, ValueError):
        return False
    return True


def sign_intent(seed: bytes, intent: PaymentIntent) -> SignedPaymentIntent:
    return SignedPaymentIntent(
        intent=intent,
        key_id=key_id_of(public_key_of(seed)),
        signature=sign(seed, signing_bytes("intent", intent)),
    )


def verify_intent(public_key: bytes, signed: SignedPaymentIntent) -> bool:
    # The bytes are rebuilt from the data itself; a client-sent copy is never trusted.
    return signed.key_id == key_id_of(public_key) and verify(
        public_key, signing_bytes("intent", signed.intent), signed.signature
    )
