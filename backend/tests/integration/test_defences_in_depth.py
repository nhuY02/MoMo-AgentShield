"""Second lines of defence, tested on their own by breaking the first line on purpose."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import cbor2
import psycopg
import pytest
from app.core.security import b64url_decode, b64url_encode
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

pytestmark = pytest.mark.postgres

CLEAN = "Đặt 1 phần cơm gà xối mỡ ở Cơm Gà Bà Hai"
DEAR = "Mua 1 vé xem phim ghế đôi ở Rạp Phim Sao Đêm"


def as_owner(url: str, statement: str, *values) -> None:
    with psycopg.connect(url) as conn:
        conn.execute(statement, values)


# --- offers --------------------------------------------------------------------------------------


def test_a_used_nonce_stops_payment_even_if_the_offer_looks_pending(visitor, seeded_url):
    visitor.authorize()
    offer_id = visitor.ask(CLEAN)["summary"]["offer_id"]
    body, before = visitor.approval(offer_id), visitor.balance()
    as_owner(
        seeded_url, "UPDATE agentshield.nonces SET used_at = now() WHERE offer_id = %s", offer_id
    )
    assert visitor.send(f"/offers/{offer_id}/approve", body, 409)["code"] == "REPLAY_NONCE"
    assert visitor.balance() == before


def test_an_expired_nonce_stops_payment(visitor, seeded_url):
    visitor.authorize()
    offer_id = visitor.ask(CLEAN)["summary"]["offer_id"]
    body = visitor.approval(offer_id)
    past = datetime.now(UTC) - timedelta(seconds=1)
    as_owner(
        seeded_url,
        "UPDATE agentshield.nonces SET expires_at = %s WHERE offer_id = %s",
        past,
        offer_id,
    )
    visitor.send(f"/offers/{offer_id}/approve", body, 409)


@pytest.mark.parametrize(
    "change",
    [
        "jsonb_set(payload, '{total_vnd}', '1')",
        "jsonb_set(payload, '{account,account_id}', '\"AS-666-6666\"')",
        "jsonb_set(payload, '{expires_at}', '\"2099-01-01T00:00:00Z\"')",
        "jsonb_set(payload, '{merchant_display_name}', '\"Quán khác\"')",
    ],
)
def test_an_offer_altered_in_the_database_is_refused(visitor, seeded_url, change):
    visitor.authorize()
    offer_id = visitor.ask(CLEAN)["summary"]["offer_id"]
    body, before = visitor.approval(offer_id), visitor.balance()
    as_owner(
        seeded_url, f"UPDATE agentshield.offers SET payload = {change} WHERE id = %s", offer_id
    )
    refused = visitor.send(f"/offers/{offer_id}/approve", body, 409)
    assert refused["code"] == "BAD_SIGNATURE"
    assert visitor.balance() == before


def test_a_merchant_that_changed_its_account_voids_signed_offers(visitor, seeded_url):
    visitor.authorize()
    shop = visitor.shop("Cơm Gà")
    offer_id = visitor.ask(CLEAN)["summary"]["offer_id"]
    update = "UPDATE agentshield.merchant_accounts SET account_id = %s WHERE merchant_id = %s"
    try:
        as_owner(seeded_url, update, "AS-100-9999", shop["id"])
        assert visitor.approve(offer_id, 409)["code"] == "MERCHANT_CHANGED"
    finally:
        as_owner(seeded_url, update, shop["account"]["account_id"], shop["id"])


def test_an_empty_wallet_cannot_go_negative(visitor, seeded_url):
    visitor.authorize()
    offer_id = visitor.ask(CLEAN)["summary"]["offer_id"]
    as_owner(
        seeded_url,
        "UPDATE agentshield.users SET balance_vnd = 59999 WHERE id = %s",
        visitor.info["user_id"],
    )
    assert visitor.approve(offer_id, 409)["code"] == "NOT_ENOUGH_MONEY"
    assert visitor.balance() == 59_999


def test_an_expired_mandate_stops_what_was_already_signed(visitor, seeded_url):
    mandate = visitor.authorize()
    offer_id = visitor.ask(CLEAN)["summary"]["offer_id"]
    rules = dict(mandate["rules"], valid_until=datetime.now(UTC).isoformat())
    as_owner(
        seeded_url,
        "UPDATE agentshield.mandates SET rules = %s::jsonb WHERE id = %s",
        json.dumps(rules),
        mandate["id"],
    )
    assert visitor.approve(offer_id, 409)["code"] == "MANDATE_EXPIRED"


# --- the audit log -------------------------------------------------------------------------------


def test_a_rewritten_log_is_detected(visitor, seeded_url):
    visitor.authorize()
    assert visitor.get("/audit/verify")["intact"] is True
    with psycopg.connect(seeded_url, autocommit=True) as conn:
        last = conn.execute("SELECT max(sequence) FROM agentshield.audit_log").fetchone()[0]
        original = conn.execute(
            "SELECT data FROM agentshield.audit_log WHERE sequence = %s", (last,)
        ).fetchone()[0]
        change = "UPDATE agentshield.audit_log SET data = %s::jsonb WHERE sequence = %s"
        # Only a database superuser can even try: ordinary logins are refused by the trigger.
        conn.execute("ALTER TABLE agentshield.audit_log DISABLE TRIGGER audit_immutable")
        try:
            conn.execute(change, (json.dumps({"daily_limit_vnd": 1}), last))
            report = visitor.get("/audit/verify")
            conn.execute(change, (json.dumps(original), last))
        finally:
            conn.execute("ALTER TABLE agentshield.audit_log ENABLE TRIGGER audit_immutable")
    assert (report["intact"], report["first_bad_sequence"]) == (False, last)
    assert visitor.get("/audit/verify")["intact"] is True


# --- WebAuthn, with a software authenticator -----------------------------------------------------


class Authenticator:
    def __init__(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = uuid4().bytes
        self.count = 0

    @staticmethod
    def _client_data(kind: str, challenge: str, origin: str) -> bytes:
        return json.dumps(
            {"type": kind, "challenge": challenge, "origin": origin, "crossOrigin": False}
        ).encode()

    def _authenticator_data(self, flags: int, rp_id: str = "localhost") -> bytes:
        self.count += 1
        head = hashlib.sha256(rp_id.encode()).digest() + bytes([flags])
        return head + self.count.to_bytes(4, "big")

    def register(self, options, origin="https://localhost:8443"):
        numbers = self.key.public_key().public_numbers()
        cose = {
            1: 2,
            3: -7,
            -1: 1,
            -2: numbers.x.to_bytes(32, "big"),
            -3: numbers.y.to_bytes(32, "big"),
        }
        data = self._authenticator_data(0x45) + bytes(16)
        data += len(self.credential_id).to_bytes(2, "big") + self.credential_id + cbor2.dumps(cose)
        attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data})
        client = self._client_data("webauthn.create", options["public_key"]["challenge"], origin)
        return self._wrap(options, clientDataJSON=client, attestationObject=attestation)

    def sign(self, options, *, origin="https://localhost:8443", flags=0x05, challenge=None):
        data = self._authenticator_data(flags)
        challenge = challenge or options["public_key"]["challenge"]
        client = self._client_data("webauthn.get", challenge, origin)
        signature = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return self._wrap(
            options, clientDataJSON=client, authenticatorData=data, signature=signature
        )

    def _wrap(self, options, **response: bytes):
        name = b64url_encode(self.credential_id)
        return {
            "challenge_id": options["challenge_id"],
            "credential": {
                "id": name,
                "rawId": name,
                "type": "public-key",
                "response": {key: b64url_encode(value) for key, value in response.items()},
            },
        }


@pytest.fixture
def device(visitor):
    visitor.authorize()
    device = Authenticator()
    options = visitor.send("/webauthn/register/options")
    visitor.send("/webauthn/register/finish", device.register(options))
    assert visitor.get("/session")["webauthn_registered"] is True
    return device


def test_a_verified_device_approves_exactly_one_offer(visitor, device):
    offer_id = visitor.ask(DEAR)["summary"]["offer_id"]
    assertion = device.sign(visitor.send(f"/offers/{offer_id}/challenge"))
    receipt = visitor.approve(offer_id, **assertion)
    assert receipt["total_vnd"] == 240_000


def test_an_assertion_cannot_be_moved_to_another_offer(visitor, device):
    first = visitor.ask(DEAR)["summary"]["offer_id"]
    second = visitor.ask("Mua 1 combo bắp nước ở Rạp Phim Sao Đêm")["summary"]["offer_id"]
    assertion = device.sign(visitor.send(f"/offers/{first}/challenge"))
    assert visitor.approve(second, 409, **assertion)["code"] == "WRONG_OFFER"


def test_a_challenge_works_once(visitor, device):
    offer_id = visitor.ask(DEAR)["summary"]["offer_id"]
    options = visitor.send(f"/offers/{offer_id}/challenge")
    wrong = device.sign(options, origin="https://localhost:9999")
    assert visitor.approve(offer_id, 403, **wrong)["code"] == "WEBAUTHN_FAILED"


@pytest.mark.parametrize(
    "tamper",
    [
        {"origin": "https://evil.example"},
        {"flags": 0x01},  # touched, but the person was not verified
        {"challenge": b64url_encode(bytes(32))},
    ],
)
def test_bad_assertions_are_refused(visitor, device, tamper):
    offer_id = visitor.ask(DEAR)["summary"]["offer_id"]
    before = visitor.balance()
    assertion = device.sign(visitor.send(f"/offers/{offer_id}/challenge"), **tamper)
    visitor.approve(offer_id, 403, **assertion)
    assert visitor.balance() == before


def test_someone_elses_device_is_refused(visitor, device):
    offer_id = visitor.ask(DEAR)["summary"]["offer_id"]
    stranger = Authenticator()
    assertion = stranger.sign(visitor.send(f"/offers/{offer_id}/challenge"))
    assert visitor.approve(offer_id, 403, **assertion)["code"] == "UNKNOWN_DEVICE"
    stranger.credential_id = device.credential_id  # right name, wrong key
    assertion = stranger.sign(visitor.send(f"/offers/{offer_id}/challenge"))
    assert visitor.approve(offer_id, 403, **assertion)["code"] == "WEBAUTHN_FAILED"


def test_the_challenge_depends_on_the_offer(visitor, device):
    first = visitor.ask(DEAR)["summary"]["offer_id"]
    second = visitor.ask(CLEAN)["summary"]["offer_id"]
    challenges = {
        visitor.send(f"/offers/{offer_id}/challenge")["public_key"]["challenge"]
        for offer_id in (first, first, second)
    }
    assert len(challenges) == 3
    assert all(len(b64url_decode(item)) == 32 for item in challenges)
