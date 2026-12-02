"""Session tokens, digests and unpadded base64url. No cryptography of our own."""

import base64
import hashlib
import hmac
import secrets


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def new_token() -> str:
    return b64url_encode(secrets.token_bytes(32))


def sha256(value: str | bytes) -> bytes:
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).digest()


def sha256_hex(value: str | bytes) -> str:
    return sha256(value).hex()


def csrf_for(session_token: str) -> str:
    # Readable only by same-origin scripts; a cross-site form can never learn it.
    return b64url_encode(sha256("agentshield:csrf:v1\n" + session_token))


def equal(left: bytes, right: bytes) -> bool:
    return hmac.compare_digest(left, right)
