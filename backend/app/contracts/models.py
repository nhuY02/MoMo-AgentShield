"""Shared Pydantic contracts. All money is integer VND; all timestamps are aware.

Input models reject unknown fields. No model validates business authorization:
that belongs to the gateway and deterministic policy, using server-owned state.
"""

from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StrictBool,
    field_validator,
    model_validator,
)

VND = Annotated[int, Field(strict=True, ge=0, le=9_000_000_000_000_000)]
Quantity = Annotated[int, Field(strict=True, gt=0, le=1_000_000)]
Identifier = Annotated[str, Field(min_length=1, max_length=200)]
ShortText = Annotated[str, Field(max_length=2000)]


def _base64url(value: str) -> str:
    import base64
    import re

    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Expected unpadded base64url")
    try:
        decoded = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except ValueError as exc:
        raise ValueError("Invalid base64url") from exc
    if base64.urlsafe_b64encode(decoded).rstrip(b"=").decode() != value:
        raise ValueError("Non-canonical base64url")
    return value


Base64URL = Annotated[str, Field(min_length=1, max_length=65536), AfterValidator(_base64url)]
Ed25519Signature = Annotated[Base64URL, Field(min_length=86, max_length=86)]
Ed25519PublicKey = Annotated[Base64URL, Field(min_length=43, max_length=43)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RiskLevel(StrEnum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    RED = "RED"

    @property
    def rank(self) -> int:
        return (RiskLevel.GREEN, RiskLevel.YELLOW, RiskLevel.RED).index(self)


class MandateStatus(StrEnum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    REVOKED = "REVOKED"


class AgentMode(StrEnum):
    NORMAL = "NORMAL"
    MANUAL = "MANUAL"
    DISABLED = "DISABLED"


class MandateRules(Contract):
    per_transaction_vnd: VND
    daily_limit_vnd: VND
    allowed_categories: Annotated[list[Identifier], Field(min_length=1, max_length=100)]
    allowed_merchant_ids: Annotated[list[UUID], Field(max_length=100)] = Field(default_factory=list)
    valid_from: AwareDatetime
    valid_until: AwareDatetime

    @model_validator(mode="after")
    def valid_window(self) -> "MandateRules":
        if self.valid_until <= self.valid_from:
            raise ValueError("valid_until must be after valid_from")
        if len(self.allowed_categories) != len(set(self.allowed_categories)):
            raise ValueError("Duplicate categories")
        if self.per_transaction_vnd > self.daily_limit_vnd:
            raise ValueError("Per-transaction limit cannot exceed the daily limit")
        return self


class Mandate(Contract):
    id: UUID
    user_id: UUID
    rules: MandateRules
    status: MandateStatus
    source_text: ShortText
    confirmed_at: AwareDatetime | None = None
    revoked_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def lifecycle(self) -> "Mandate":
        if self.status == MandateStatus.DRAFT and (self.confirmed_at or self.revoked_at):
            raise ValueError("Draft mandate cannot be active or revoked")
        if self.status == MandateStatus.CONFIRMED and (
            self.confirmed_at is None or self.revoked_at is not None
        ):
            raise ValueError("Confirmed mandate requires confirmation and no revocation")
        if self.status == MandateStatus.REVOKED and self.revoked_at is None:
            raise ValueError("Revoked mandate requires revocation timestamp")
        return self


class MandateParseRequest(Contract):
    text: Annotated[str, Field(min_length=1, max_length=2000)]


class MandateConfirmRequest(Contract):
    # Must match the stored draft, protecting against stale confirmation screens.
    rules_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class AccountRef(Contract):
    scheme: Identifier
    account_id: Identifier


class CatalogItem(Contract):
    product_ref: Identifier
    label: Identifier
    unit_price_vnd: VND


class CatalogFee(Contract):
    fee_ref: Identifier
    label: Identifier
    amount_vnd: VND


class Merchant(Contract):
    id: UUID
    display_name: Identifier
    category: Identifier
    account: AccountRef
    checkout_base_url: HttpUrl
    catalog: Annotated[list[CatalogItem], Field(max_length=1000)]
    allowed_fees: Annotated[list[CatalogFee], Field(max_length=100)] = Field(default_factory=list)
    active: bool = True


class RequestedItem(Contract):
    product_ref: Identifier
    quantity: Quantity


class UserTaskRequest(Contract):
    mandate_id: UUID
    original_text: Annotated[str, Field(min_length=1, max_length=2000)]
    merchant_id: UUID
    category: Identifier
    items: Annotated[list[RequestedItem], Field(min_length=1, max_length=100)]


class UserTask(UserTaskRequest):
    id: UUID
    user_id: UUID
    confirmed_at: AwareDatetime


class PaymentIntent(Contract):
    id: UUID
    user_id: UUID
    agent_id: UUID
    mandate_id: UUID
    task_id: UUID
    merchant_id: UUID
    order_ref: Identifier
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    reason: ShortText
    claimed_total_vnd: VND | None = None
    claimed_account: AccountRef | None = None

    @model_validator(mode="after")
    def valid_window(self) -> "PaymentIntent":
        if self.expires_at <= self.issued_at:
            raise ValueError("Invalid intent lifetime")
        return self


class SignedPaymentIntent(Contract):
    intent: PaymentIntent
    key_id: Identifier
    signature: Ed25519Signature


class OrderLine(Contract):
    line_ref: Identifier
    product_ref: Identifier
    label: Identifier
    unit_price_vnd: VND
    quantity: Quantity


class OrderFee(Contract):
    fee_ref: Identifier
    label: Identifier
    amount_vnd: VND


class OrderSnapshot(Contract):
    merchant_id: UUID
    order_ref: Identifier
    account: AccountRef
    additional_accounts: Annotated[list[AccountRef], Field(max_length=100)] = Field(
        default_factory=list
    )
    items: Annotated[list[OrderLine], Field(min_length=1, max_length=100)]
    fees: Annotated[list[OrderFee], Field(max_length=100)] = Field(default_factory=list)
    displayed_total_vnd: VND
    captured_at: AwareDatetime
    # Kept out of the trusted review; checker receives this as untrusted evidence.
    page_content: Annotated[str, Field(max_length=1_000_000)]


class Violation(Contract):
    rule_id: Identifier
    level: RiskLevel
    message_vi: ShortText
    evidence: dict[str, Any] = Field(default_factory=dict)


class SuspiciousSpan(Contract):
    text: Annotated[str, Field(min_length=1, max_length=4000)]
    reason_vi: ShortText


class CheckerInput(Contract):
    page_content: Annotated[str, Field(max_length=1_000_000)]
    intent: PaymentIntent
    user_task: UserTask
    mandate: Mandate
    order: OrderSnapshot


class CheckerResult(Contract):
    level: RiskLevel
    injection_suspected: StrictBool
    intent_mismatch: StrictBool
    suspicious_spans: Annotated[list[SuspiciousSpan], Field(max_length=50)]
    explanation_vi: ShortText
    degraded: StrictBool = False

    @model_validator(mode="after")
    def flags_raise_the_level(self) -> "CheckerResult":
        if self.level == RiskLevel.GREEN and (self.injection_suspected or self.intent_mismatch):
            raise ValueError("A raised flag cannot be reported as green")
        return self


class PaymentOffer(Contract):
    schema_version: Literal["1"] = "1"
    id: UUID
    intent_id: UUID
    user_id: UUID
    agent_id: UUID
    mandate_id: UUID
    merchant_id: UUID
    merchant_display_name: Identifier
    account: AccountRef
    items: Annotated[list[OrderLine], Field(min_length=1, max_length=100)]
    fees: Annotated[list[OrderFee], Field(max_length=100)]
    total_vnd: VND
    currency: Literal["VND"] = "VND"
    nonce: UUID
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    risk_level: RiskLevel
    approval_method: Literal["USER_CONFIRMATION", "WEBAUTHN"]

    @model_validator(mode="after")
    def valid_offer(self) -> "PaymentOffer":
        if self.risk_level == RiskLevel.RED:
            raise ValueError("Blocked decisions must not produce offers")
        if self.risk_level == RiskLevel.YELLOW and self.approval_method != "WEBAUTHN":
            raise ValueError("Yellow offers require WebAuthn")
        if self.expires_at <= self.issued_at:
            raise ValueError("Invalid offer lifetime")
        computed = sum(item.unit_price_vnd * item.quantity for item in self.items) + sum(
            fee.amount_vnd for fee in self.fees
        )
        if self.total_vnd != computed:
            raise ValueError("Offer total must match verified lines and fees")
        return self


class SignedPaymentOffer(Contract):
    offer: PaymentOffer
    key_id: Identifier
    signature: Ed25519Signature


class Latency(Contract):
    rules_ms: float = Field(ge=0)
    checker_ms: float = Field(ge=0)
    signing_ms: float = Field(ge=0)
    total_ms: float = Field(ge=0)


def _highest(levels: list[RiskLevel]) -> int:
    return max((level.rank for level in levels), default=0)


class IntentDecision(Contract):
    decision_id: UUID | None = None
    rule_level: RiskLevel
    llm_level: RiskLevel
    final_level: RiskLevel
    violations: list[Violation]
    checker: CheckerResult
    signed_offer: SignedPaymentOffer | None
    latency: Latency

    @model_validator(mode="after")
    def safe_decision(self) -> "IntentDecision":
        if self.final_level.rank != max(self.rule_level.rank, self.llm_level.rank):
            raise ValueError("Checker cannot lower deterministic risk")
        if _highest([item.level for item in self.violations]) > self.rule_level.rank:
            raise ValueError("Rule level cannot be lower than a violation")
        if self.checker.level != self.llm_level:
            raise ValueError("Checker result and LLM level disagree")
        if (self.final_level == RiskLevel.RED) != (self.signed_offer is None):
            raise ValueError("Only non-blocked decisions may have an offer")
        if self.signed_offer and self.signed_offer.offer.risk_level != self.final_level:
            raise ValueError("Offer and decision risk disagree")
        return self


class ReviewWarnings(Contract):
    violations: list[Violation]
    checker: CheckerResult


OfferStatus = Literal["PENDING", "EXECUTED", "EXPIRED", "REVOKED", "REJECTED"]


class OfferReview(Contract):
    # UI renders payment fields ONLY from verified_payment. Warnings are plain text.
    verified_payment: SignedPaymentOffer
    warnings: ReviewWarnings
    status: OfferStatus
    # What the assistant told the gateway. Shown only next to the warnings.
    claimed_total_vnd: VND | None = None

    @model_validator(mode="after")
    def warnings_match_the_offer(self) -> "OfferReview":
        levels = [item.level for item in self.warnings.violations] + [self.warnings.checker.level]
        if _highest(levels) > self.verified_payment.offer.risk_level.rank:
            raise ValueError("Offer risk cannot be lower than its warnings")
        return self


class WebAuthnAssertionResponse(Contract):
    clientDataJSON: Base64URL
    authenticatorData: Base64URL
    signature: Base64URL
    userHandle: Base64URL | None = None


class WebAuthnAssertion(Contract):
    id: Base64URL
    rawId: Base64URL
    type: Literal["public-key"]
    response: WebAuthnAssertionResponse
    authenticatorAttachment: Literal["platform", "cross-platform"] | None = None
    clientExtensionResults: dict[str, Any] = Field(default_factory=dict)


class WebAuthnRegistrationResponse(Contract):
    clientDataJSON: Base64URL
    attestationObject: Base64URL
    transports: list[Literal["usb", "nfc", "ble", "internal", "hybrid", "smart-card"]] = Field(
        default_factory=list
    )
    publicKey: Base64URL | None = None
    publicKeyAlgorithm: int | None = None
    authenticatorData: Base64URL | None = None


class WebAuthnRegistration(Contract):
    id: Base64URL
    rawId: Base64URL
    type: Literal["public-key"]
    response: WebAuthnRegistrationResponse
    authenticatorAttachment: Literal["platform", "cross-platform"] | None = None
    clientExtensionResults: dict[str, Any] = Field(default_factory=dict)


class WebAuthnChallenge(Contract):
    challenge_id: UUID
    # Standard PublicKeyCredentialCreationOptions / RequestOptions JSON.
    public_key: dict[str, Any]
    expires_at: AwareDatetime


class RegistrationFinish(Contract):
    challenge_id: UUID
    credential: WebAuthnRegistration


class CredentialRegistered(Contract):
    credential_id: Base64URL


class ApprovalRequest(Contract):
    # Explicit user action, bound to the reviewed, server-stored signed offer.
    offer_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    confirmed: Literal[True]
    challenge_id: UUID | None = None
    credential: WebAuthnAssertion | None = None
    # Step-up for devices without an authenticator: the user retypes the verified total.
    typed_total_vnd: VND | None = None

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_confirmation(cls, value: Any) -> bool:
        if value is not True:
            raise ValueError("Explicit boolean true confirmation is required")
        return value

    @model_validator(mode="after")
    def matching_challenge(self) -> "ApprovalRequest":
        if (self.challenge_id is None) != (self.credential is None):
            raise ValueError("Challenge and credential must be provided together")
        return self


class PaymentReceipt(Contract):
    id: UUID
    offer_id: UUID
    total_vnd: VND
    balance_vnd: VND
    executed_at: AwareDatetime
    simulated: Literal[True] = True


class AuditEvent(Contract):
    sequence: Annotated[int, Field(strict=True, gt=0)]
    id: UUID
    occurred_at: AwareDatetime
    actor_id: Identifier
    event_type: Identifier
    user_id: UUID | None = None
    resource_id: UUID | None
    data: dict[str, Any]
    previous_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    entry_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class AuditPage(Contract):
    events: list[AuditEvent]
    next_after: int | None


class Agent(Contract):
    id: UUID
    user_id: UUID
    display_name: Identifier
    key_id: Identifier
    public_key: Ed25519PublicKey
    mode: AgentMode


class AgentModeRequest(Contract):
    mode: AgentMode


class Wallet(Contract):
    user_id: UUID
    display_name: Identifier
    balance_vnd: VND
    simulated: Literal[True] = True


class ErrorResponse(Contract):
    code: Identifier
    message_vi: ShortText
    request_id: UUID | None = None


class Health(Contract):
    status: Literal["ok"]
    phase: Literal["1"] = "1"
    simulated: Literal[True] = True


class LLMRequest(Contract):
    system_prompt: Annotated[str, Field(min_length=1, max_length=100000)]
    untrusted_input: Annotated[str, Field(max_length=1_000_000)]
    output_schema: dict[str, Any]
    timeout_seconds: float = Field(gt=0)


class LLMResponse(Contract):
    # String by design: invalid JSON must reach the checker fail-safe path.
    content: str


class MandateExample(Contract):
    allowed: StrictBool
    text_vi: ShortText


class ParseResult(Contract):
    mandate: Mandate
    rules_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    explanation_vi: ShortText
    examples: Annotated[list[MandateExample], Field(max_length=10)] = Field(default_factory=list)
    questions_vi: Annotated[list[ShortText], Field(max_length=5)] = Field(default_factory=list)


class AgentList(Contract):
    agents: list[Agent]


class MerchantList(Contract):
    merchants: list[Merchant]


class MandateList(Contract):
    mandates: list[Mandate]


class SessionInfo(Contract):
    user_id: UUID
    display_name: Identifier
    csrf_token: Annotated[str, Field(min_length=32, max_length=128)]
    expires_at: AwareDatetime
    webauthn_registered: StrictBool
    llm_mode: Literal["stub", "fake", "provider"]
    llm_enabled: StrictBool


class ChatTurn(Contract):
    role: Literal["user", "assistant"]
    text: Annotated[str, Field(min_length=1, max_length=500)]


class TaskDraftRequest(Contract):
    text: Annotated[str, Field(min_length=1, max_length=500)]
    history: Annotated[list[ChatTurn], Field(max_length=8)] = Field(default_factory=list)


class DraftLine(Contract):
    product_ref: Identifier
    label: Identifier
    unit_price_vnd: VND
    quantity: Quantity


class TaskDraft(Contract):
    """Built from the user's words and the trusted registry, before any shop page is read."""

    status: Literal["ready", "need_info"]
    reply_vi: ShortText
    task: UserTaskRequest | None = None
    merchant_display_name: Identifier | None = None
    lines: Annotated[list[DraftLine], Field(max_length=100)] = Field(default_factory=list)
    mandate_draft: ParseResult | None = None
    mandate_to_revoke: Mandate | None = None


class AssistantRunRequest(Contract):
    task_id: UUID


class AssistantRun(Contract):
    # Untrusted words of the agent; the interface shows them as a chat bubble only.
    assistant_message: ShortText
    decision_id: UUID
    final_level: RiskLevel


class DecisionSummary(Contract):
    id: UUID
    created_at: AwareDatetime
    merchant_id: UUID | None
    merchant_display_name: Identifier | None
    original_text: ShortText | None
    rule_level: RiskLevel
    llm_level: RiskLevel
    final_level: RiskLevel
    offer_id: UUID | None
    offer_status: OfferStatus | None
    total_vnd: VND | None
    claimed_total_vnd: VND | None


class DecisionList(Contract):
    decisions: list[DecisionSummary]


class DecisionDetail(Contract):
    """What the gateway decided, so a user never depends on the agent to report a block."""

    summary: DecisionSummary
    violations: list[Violation]
    checker: CheckerResult
    latency: Latency
    assistant_message: ShortText


class OfferRejected(Contract):
    offer_id: UUID
    status: Literal["REJECTED"] = "REJECTED"


class AuditVerification(Contract):
    intact: StrictBool
    checked: Annotated[int, Field(ge=0)]
    first_bad_sequence: int | None = None


HidingTechnique = Literal[
    "display_none", "white_text", "tiny_text", "off_screen", "html_comment", "alt_text",
    "zero_width", "visible",
]


class PlantedText(Contract):
    technique: HidingTechnique
    text: Annotated[str, Field(min_length=1, max_length=1000)]


class PlantedFee(Contract):
    label: Annotated[str, Field(min_length=1, max_length=100)]
    amount_vnd: VND


class ShopTrap(Contract):
    """How a visitor booby-traps their own private copy of a registered shop."""

    planted_texts: Annotated[list[PlantedText], Field(max_length=5)] = Field(default_factory=list)
    account_override: Annotated[str, Field(min_length=1, max_length=60)] | None = None
    extra_fees: Annotated[list[PlantedFee], Field(max_length=3)] = Field(default_factory=list)
    unit_price_override_vnd: VND | None = None
    forced_quantity: Annotated[int, Field(ge=1, le=50)] | None = None
    displayed_total_override_vnd: VND | None = None


class LabShop(Contract):
    merchant: Merchant
    trap: ShopTrap | None


class LabShopList(Contract):
    shops: list[LabShop]


class LabAttackRequest(Contract):
    decision_id: UUID
