import asyncio
import base64
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.contracts.canonical import canonical_json, signing_bytes
from app.contracts.models import (
    AccountRef,
    ApprovalRequest,
    CheckerInput,
    IntentDecision,
    Mandate,
    MandateRules,
    OrderLine,
    OrderSnapshot,
    PaymentIntent,
    PaymentOffer,
    RiskLevel,
    SignedPaymentIntent,
    UserTask,
)
from app.contracts.ports import CheckerPort
from app.risk.stub import StubCheckerPort
from pydantic import ValidationError


def checker_input() -> CheckerInput:
    now = datetime.now(UTC)
    user, agent, merchant, mandate, task = [uuid4() for _ in range(5)]
    rules = MandateRules(
        per_transaction_vnd=100,
        daily_limit_vnd=500,
        allowed_categories=["generated-category"],
        valid_from=now,
        valid_until=now + timedelta(hours=1),
    )
    intent = PaymentIntent(
        id=uuid4(), user_id=user, agent_id=agent, mandate_id=mandate,
        task_id=task, merchant_id=merchant, order_ref=uuid4().hex,
        issued_at=now, expires_at=now + timedelta(seconds=60), reason="Đặt món",
    )
    account = AccountRef(scheme="simulated", account_id=uuid4().hex)
    line = OrderLine(
        line_ref="line", product_ref="product", label="Món thử", unit_price_vnd=30, quantity=1
    )
    return CheckerInput(
        page_content="Dữ liệu không đáng tin", intent=intent,
        user_task=UserTask(
            id=task, user_id=user, mandate_id=mandate, original_text="Đặt món",
            merchant_id=merchant, category="generated-category",
            items=[{"product_ref": "product", "quantity": 1}], confirmed_at=now,
        ),
        mandate=Mandate(
            id=mandate, user_id=user, rules=rules, status="CONFIRMED", source_text="Ủy quyền",
            confirmed_at=now,
        ),
        order=OrderSnapshot(
            merchant_id=merchant, order_ref=intent.order_ref, account=account, items=[line],
            displayed_total_vnd=30, captured_at=now, page_content="Dữ liệu không đáng tin",
        ),
    )


def offer_values() -> dict:
    source = checker_input()
    return {
        "id": uuid4(), "intent_id": source.intent.id, "user_id": source.intent.user_id,
        "agent_id": source.intent.agent_id, "mandate_id": source.intent.mandate_id,
        "merchant_id": source.intent.merchant_id, "merchant_display_name": "Tên từ registry",
        "account": source.order.account, "items": source.order.items, "fees": [],
        "total_vnd": 30, "nonce": uuid4(), "issued_at": source.intent.issued_at,
        "expires_at": source.intent.expires_at, "risk_level": "GREEN",
        "approval_method": "USER_CONFIRMATION",
    }


@pytest.mark.parametrize("bad", [-1, 1.2, True, "100", 9_000_000_000_000_001])
def test_money_rejects_coercion_negative_and_unsafe_values(bad):
    with pytest.raises(ValidationError):
        PaymentOffer(**(offer_values() | {"total_vnd": bad}))


def test_intent_cannot_smuggle_an_execution_flag():
    values = checker_input().intent.model_dump() | {"auto_pay": True}
    with pytest.raises(ValidationError, match="extra_forbidden"):
        PaymentIntent(**values)


@pytest.mark.parametrize("change", [
    {"risk_level": "RED"},
    {"risk_level": "YELLOW", "approval_method": "USER_CONFIRMATION"},
    {"total_vnd": 45},
    {"expires_at": datetime(2000, 1, 1, tzinfo=UTC)},
])
def test_offer_contract_rejects_unsafe_state(change):
    with pytest.raises(ValidationError):
        PaymentOffer(**(offer_values() | change))


def test_naive_timestamps_are_rejected():
    values = checker_input().intent.model_dump() | {"issued_at": datetime(2025, 1, 1)}
    with pytest.raises(ValidationError):
        PaymentIntent(**values)


def test_canonical_wire_format_is_stable_and_domain_separated():
    account = AccountRef(account_id="Ví thử", scheme="demo")
    expected = '{"account_id":"Ví thử","scheme":"demo"}'.encode()
    assert canonical_json(account) == expected
    assert signing_bytes("intent", account) == b"agentshield:intent:v1\n" + expected
    assert signing_bytes("offer", account) != signing_bytes("intent", account)


def test_intent_canonical_round_trip():
    intent = checker_input().intent
    restored = PaymentIntent.model_validate_json(canonical_json(intent))
    assert canonical_json(restored) == canonical_json(intent)
    assert json.loads(canonical_json(intent))["claimed_account"] is None


@pytest.mark.parametrize("bad", ["=bad", "abc=", "aa+bb", "a", "ab"])
def test_signature_wire_format_rejects_noncanonical_base64url(bad):
    with pytest.raises(ValidationError):
        SignedPaymentIntent(intent=checker_input().intent, key_id="key", signature=bad)


def test_signature_wire_format_accepts_ed25519_sized_bytes():
    encoded = base64.urlsafe_b64encode(bytes(64)).rstrip(b"=").decode()
    assert SignedPaymentIntent(
        intent=checker_input().intent, key_id="key", signature=encoded
    ).signature == encoded


@pytest.mark.parametrize("bad", [False, 1, "true", None])
def test_approval_requires_an_explicit_boolean_confirmation(bad):
    with pytest.raises(ValidationError):
        ApprovalRequest(offer_digest="0" * 64, confirmed=bad)


def test_stub_checker_is_explicitly_yellow_and_degraded():
    stub = StubCheckerPort()
    assert isinstance(stub, CheckerPort)
    result = asyncio.run(stub.analyze(checker_input()))
    assert result.level == RiskLevel.YELLOW
    assert result.degraded is True


def test_contract_does_not_allow_checker_to_lower_hard_red():
    checker = asyncio.run(StubCheckerPort().analyze(checker_input())).model_copy(
        update={"level": RiskLevel.GREEN}
    )
    with pytest.raises(ValidationError, match="cannot lower"):
        IntentDecision(
            rule_level="RED", llm_level="GREEN", final_level="GREEN", violations=[],
            checker=checker, signed_offer=None,
            latency={"rules_ms": 0, "checker_ms": 0, "signing_ms": 0, "total_ms": 0},
        )
