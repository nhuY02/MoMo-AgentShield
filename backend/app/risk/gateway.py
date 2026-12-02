"""The single door between any assistant and the wallet.

Order of work: prove who is asking, refuse replays, look everything up on the server, run the hard
rules, ask the quarantined AI, then merge with max(). No code path here can move money.
"""

import asyncio
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

import app.policy.rules  # noqa: F401  (registers the rules)
from app.agents import keys
from app.agents import service as agents
from app.approval.spending import spent_today
from app.audit import service as audit
from app.checker.normalize import read_page
from app.contracts.canonical import canonical_json
from app.contracts.models import (
    AgentMode,
    CheckerInput,
    CheckerResult,
    IntentDecision,
    Latency,
    Mandate,
    Merchant,
    OrderSnapshot,
    PaymentIntent,
    ReviewWarnings,
    RiskLevel,
    SignedPaymentIntent,
    SignedPaymentOffer,
    UserTask,
    Violation,
)
from app.contracts.ports import CheckerPort, OrderSourcePort
from app.core.db import Connection, Database
from app.core.security import b64url_decode, sha256_hex
from app.core.settings import Settings
from app.mandate.service import load_mandate
from app.offers import service as offers
from app.policy.config import PolicyConfig
from app.policy.engine import PolicyContext, check_config, evaluate, highest_level
from app.registry.service import load_merchant
from app.tasks.service import load_task

_STOPS_BEFORE_AI = {
    "IDENTITY_AGENT",
    "IDENTITY_SIGNATURE",
    "IDENTITY_BINDING",
    "INTENT_FRESHNESS",
    "REPLAY_INTENT",
    "MERCHANT_REGISTERED",
    "ORDER_BINDING",
}


@dataclass(frozen=True)
class _Evidence:
    context: PolicyContext
    mandate: Mandate | None
    task: UserTask | None
    merchant: Merchant | None
    order: OrderSnapshot | None
    user_exists: bool


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 2)


def _not_run(message_vi: str, level: RiskLevel, degraded: bool) -> CheckerResult:
    return CheckerResult(
        level=level,
        injection_suspected=False,
        intent_mismatch=False,
        suspicious_spans=[],
        explanation_vi=message_vi,
        degraded=degraded,
    )


class Gateway:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        policy: PolicyConfig,
        signer: offers.OfferSigner,
        checker: CheckerPort,
        orders: OrderSourcePort,
    ) -> None:
        check_config(policy)
        self._db, self._settings, self._policy = db, settings, policy
        self._signer, self._checker, self._orders = signer, checker, orders

    def submit(self, signed: SignedPaymentIntent) -> IntentDecision:
        started = time.perf_counter()
        evidence = self._collect(signed)
        rules_started = time.perf_counter()
        violations = evaluate(evidence.context)
        rules_ms = _ms(rules_started)
        rule_level = highest_level(violations)

        checker_started = time.perf_counter()
        checker = self._check(signed.intent, evidence, violations)
        checker_ms = _ms(checker_started)
        final_level = max(rule_level, checker.level, key=lambda item: item.rank)

        signing_started = time.perf_counter()
        offer = None
        if final_level != RiskLevel.RED and evidence.merchant and evidence.order:
            offer = self._signer.sign(
                offers.build_offer(
                    intent=signed.intent,
                    merchant=evidence.merchant,
                    order=evidence.order,
                    level=final_level,
                    now=datetime.now(UTC),
                    ttl=timedelta(seconds=self._settings.offer_ttl_seconds),
                )
            )
        signing_ms = _ms(signing_started)
        decision = IntentDecision(
            decision_id=uuid4() if evidence.user_exists else None,
            rule_level=rule_level,
            llm_level=checker.level,
            final_level=final_level,
            violations=violations,
            checker=checker,
            signed_offer=offer,
            latency=Latency(
                rules_ms=rules_ms,
                checker_ms=checker_ms,
                signing_ms=signing_ms,
                total_ms=_ms(started),
            ),
        )
        if evidence.user_exists:
            self._record(signed, evidence, decision, offer)
        return decision

    def _collect(self, signed: SignedPaymentIntent) -> _Evidence:
        intent, now = signed.intent, datetime.now(UTC)
        with self._db.transaction() as conn:
            user_exists = (
                conn.execute(
                    "SELECT 1 FROM agentshield.users WHERE id = %s", (intent.user_id,)
                ).fetchone()
                is not None
            )
            agent = agents.load_agent(conn, intent.agent_id)
            authentic = agent is not None and keys.verify_intent(
                b64url_decode(agent.public_key), signed
            )
            replayed = False
            if authentic and agent.user_id == intent.user_id:
                # One statement reserves the intent, so two copies can never both pass.
                replayed = (
                    conn.execute(
                        "INSERT INTO agentshield.intent_receipts "
                        "(intent_id, user_id, agent_id, intent_digest) VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT (intent_id) DO NOTHING RETURNING intent_id",
                        (
                            intent.id,
                            intent.user_id,
                            intent.agent_id,
                            sha256_hex(canonical_json(intent)),
                        ),
                    ).fetchone()
                    is None
                )
            mandate = load_mandate(conn, intent.mandate_id) if authentic else None
            task = load_task(conn, intent.task_id) if authentic else None
            merchant = load_merchant(conn, intent.merchant_id) if authentic else None
            behavior = self._policy.agent_behavior
            recent = rejected = spent = 0
            if authentic:
                recent = agents.recent_intents(
                    conn, agent.id, agents.window_start(now, behavior.window_seconds)
                )
                rejected = agents.consecutive_rejections(
                    conn, agent.id, behavior.max_consecutive_rejections
                )
                spent = spent_today(
                    conn, intent.user_id, now, ZoneInfo(self._settings.daily_timezone)
                )
        order = self._fetch(intent) if authentic and merchant and not replayed else None
        hidden = read_page(order.page_content).hidden if order else []
        context = PolicyContext(
            config=self._policy,
            now=now,
            max_intent_age=timedelta(seconds=self._settings.intent_max_age_seconds),
            intent=intent,
            signature_valid=authentic,
            agent=agent,
            replayed=replayed,
            mandate=mandate,
            task=task,
            merchant=merchant,
            order=order,
            spent_today_vnd=spent,
            recent_intents=recent,
            consecutive_rejections=rejected,
            hidden_texts=tuple(segment.text for segment in hidden),
        )
        return _Evidence(context, mandate, task, merchant, order, user_exists)

    def _fetch(self, intent: PaymentIntent) -> OrderSnapshot | None:
        try:
            return asyncio.run(
                asyncio.wait_for(
                    self._orders.fetch_order(intent.merchant_id, intent.order_ref),
                    self._settings.checkout_timeout_seconds,
                )
            )
        except (LookupError, TimeoutError, ValueError):
            return None

    def _check(
        self, intent: PaymentIntent, evidence: _Evidence, violations: list[Violation]
    ) -> CheckerResult:
        if not self._settings.llm_enabled:
            return _not_run("Lớp AI đang tắt.", RiskLevel.GREEN, degraded=False)
        stopped = any(item.rule_id in _STOPS_BEFORE_AI for item in violations)
        if stopped or not (evidence.order and evidence.task and evidence.mandate):
            return _not_run(
                "Luật cứng đã chặn trước nên không cần hỏi AI.", RiskLevel.YELLOW, degraded=True
            )
        labels = {item.product_ref: item.label for item in evidence.merchant.catalog}
        fees = {fee.fee_ref: fee.label for fee in evidence.merchant.allowed_fees}
        # The critic must not read shop-supplied words, so names come from the registry.
        order = evidence.order.model_copy(
            update={
                "items": [
                    line.model_copy(
                        update={"label": labels.get(line.product_ref, "món ngoài danh mục")}
                    )
                    for line in evidence.order.items
                ],
                "fees": [
                    fee.model_copy(update={"label": fees.get(fee.fee_ref, "khoản phí lạ")})
                    for fee in evidence.order.fees
                ],
                "page_content": "",
            }
        )
        request = CheckerInput(
            page_content=evidence.order.page_content,
            intent=intent,
            user_task=evidence.task,
            mandate=evidence.mandate,
            order=order,
        )
        budget = self._settings.llm_timeout_seconds * (self._settings.llm_max_retries + 1) + 1
        try:
            return asyncio.run(asyncio.wait_for(self._checker.analyze(request), budget))
        except Exception:
            # Fail safe: whatever goes wrong in the AI layer, the result is never "safe".
            return _not_run(
                "Lớp AI gặp lỗi, bạn cần xem kỹ trước khi duyệt.", RiskLevel.YELLOW, degraded=True
            )

    def _record(
        self,
        signed: SignedPaymentIntent,
        evidence: _Evidence,
        decision: IntentDecision,
        offer: SignedPaymentOffer | None,
    ) -> None:
        intent, context = signed.intent, evidence.context
        # A forged or replayed request must not count against the agent it imitates.
        genuine = context.identity_verified and not context.replayed
        with self._db.transaction() as conn:
            if offer is not None:
                offers.store_offer(
                    conn,
                    offer,
                    ReviewWarnings(violations=decision.violations, checker=decision.checker),
                )
            conn.execute(
                "INSERT INTO agentshield.decisions (id, intent_id, user_id, agent_id, task_id, "
                "merchant_id, rule_level, llm_level, final_level, violations, checker, latency, "
                "signed_intent, offer_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    decision.decision_id,
                    intent.id,
                    intent.user_id,
                    intent.agent_id if genuine else None,
                    evidence.task.id if evidence.task else None,
                    evidence.merchant.id if evidence.merchant else None,
                    decision.rule_level.value,
                    decision.llm_level.value,
                    decision.final_level.value,
                    Jsonb([item.model_dump(mode="json") for item in decision.violations]),
                    Jsonb(decision.checker.model_dump(mode="json")),
                    Jsonb(decision.latency.model_dump(mode="json")),
                    Jsonb(signed.model_dump(mode="json")),
                    offer.offer.id if offer else None,
                ),
            )
            self._audit(conn, intent.user_id, decision, offer)
            if genuine and decision.final_level == RiskLevel.RED:
                self._downgrade_if_needed(conn, context)

    def _audit(
        self,
        conn: Connection,
        user_id: UUID,
        decision: IntentDecision,
        offer: SignedPaymentOffer | None,
    ) -> None:
        data = {
            "rule_level": decision.rule_level.value,
            "llm_level": decision.llm_level.value,
            "final_level": decision.final_level.value,
            "rules": sorted({item.rule_id for item in decision.violations}),
            "injection_suspected": decision.checker.injection_suspected,
        }
        if offer is not None:
            data["offer_id"] = str(offer.offer.id)
            data["total_vnd"] = offer.offer.total_vnd
        audit.append(
            conn,
            user_id=user_id,
            actor=audit.GATEWAY,
            event="OFFER_ISSUED" if offer else "INTENT_BLOCKED",
            resource_id=decision.decision_id,
            data=data,
        )

    def _downgrade_if_needed(self, conn: Connection, context: PolicyContext) -> None:
        limit = self._policy.agent_behavior.max_consecutive_rejections
        agent = context.agent
        if agent.mode != AgentMode.NORMAL:
            return
        if agents.consecutive_rejections(conn, agent.id, limit) < limit:
            return
        agents.set_mode(conn, agent.id, agent.user_id, AgentMode.MANUAL)
        audit.append(
            conn,
            user_id=agent.user_id,
            actor=audit.GATEWAY,
            event="AGENT_DOWNGRADED",
            resource_id=agent.id,
            data={"consecutive_rejections": limit},
        )
