"""Phase-zero executable API contract. Business endpoints stay closed (503).

No placeholder approves mandates, returns green, fabricates a signature or debits money.
Antigravity-owned endpoints are declared here for the common OpenAPI boundary only.
"""

from typing import Annotated, NoReturn
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.security import APIKeyCookie, APIKeyHeader

from app.contracts.models import (
    Agent,
    AgentList,
    AgentModeRequest,
    ApprovalRequest,
    AuditPage,
    CheckerInput,
    CheckerResult,
    CredentialRegistered,
    ErrorResponse,
    Health,
    IntentDecision,
    Mandate,
    MandateConfirmRequest,
    MandateParseRequest,
    MerchantList,
    OfferReview,
    OrderSnapshot,
    ParseResult,
    PaymentReceipt,
    RegistrationFinish,
    SignedPaymentIntent,
    UserTask,
    UserTaskRequest,
    Wallet,
    WebAuthnChallenge,
)
from app.core.settings import Settings

router = APIRouter(responses={503: {"model": ErrorResponse}})
session = APIKeyCookie(name="agentshield_session", scheme_name="UserSession", auto_error=False)
internal = APIKeyHeader(name="X-Internal-Token", scheme_name="InternalToken", auto_error=False)


def pending() -> NoReturn:
    raise HTTPException(
        status_code=503,
        detail={"code": "PHASE_NOT_IMPLEMENTED", "message_vi": "Chức năng chưa được tích hợp."},
    )


def user_session(_: str | None = Depends(session)) -> NoReturn:
    # Real session lookup arrives with approval; deny all in the meantime.
    pending()


def user_action(
    token: Annotated[str, Header(alias="X-CSRF-Token")],
    _: str | None = Depends(user_session),
) -> NoReturn:
    pending()


def internal_caller(_: str | None = Depends(internal)) -> NoReturn:
    pending()


User = Annotated[None, Depends(user_session)]
Action = Annotated[None, Depends(user_action)]
Internal = Annotated[None, Depends(internal_caller)]


@router.get("/health/live", response_model=Health, tags=["infrastructure"])
def live() -> Health:
    return Health(status="ok")


@router.get("/health/ready", response_model=Health, tags=["infrastructure"])
def ready() -> Health:
    settings = Settings()
    if settings.database_url is None:
        pending()
    try:
        with psycopg.connect(
            settings.database_url.get_secret_value(),
            connect_timeout=settings.db_connect_timeout_seconds,
        ) as conn:
            row = conn.execute(
                "SELECT to_regclass('agentshield.nonces') IS NOT NULL "
                "AND to_regclass('agentshield.audit_log') IS NOT NULL"
            ).fetchone()
            if row is None or not row[0]:
                pending()
    except psycopg.Error:
        pending()
    return Health(status="ok")


@router.get("/wallet", response_model=Wallet, tags=["wallet"])
def wallet(user: User) -> Wallet:
    pending()


@router.get("/merchants", response_model=MerchantList, tags=["registry"])
def merchants(user: User) -> MerchantList:
    pending()


@router.post("/mandates/parse", response_model=ParseResult, tags=["mandates"])
def parse_mandate(body: MandateParseRequest, user: Action) -> ParseResult:
    pending()


@router.post("/mandates/{mandate_id}/confirm", response_model=Mandate, tags=["mandates"])
def confirm_mandate(mandate_id: UUID, body: MandateConfirmRequest, user: Action) -> Mandate:
    pending()


@router.post("/mandates/{mandate_id}/revoke", response_model=Mandate, tags=["mandates"])
def revoke_mandate(mandate_id: UUID, user: Action) -> Mandate:
    pending()


@router.post("/tasks", response_model=UserTask, tags=["assistant"])
def create_task(body: UserTaskRequest, user: Action) -> UserTask:
    pending()


@router.post("/intents", response_model=IntentDecision, tags=["intents"])
def submit_intent(body: SignedPaymentIntent) -> IntentDecision:
    # Agent authentication is the signature envelope, never a user approval credential.
    pending()


@router.post("/checker/analyze", response_model=CheckerResult, tags=["internal"])
def analyze(body: CheckerInput, caller: Internal) -> CheckerResult:
    pending()


@router.get("/offers/{offer_id}/review", response_model=OfferReview, tags=["approval"])
def review(offer_id: UUID, user: User) -> OfferReview:
    pending()


@router.post("/offers/{offer_id}/challenge", response_model=WebAuthnChallenge, tags=["approval"])
def approval_challenge(offer_id: UUID, user: Action) -> WebAuthnChallenge:
    pending()


@router.post("/offers/{offer_id}/approve", response_model=PaymentReceipt, tags=["approval"])
def approve(offer_id: UUID, body: ApprovalRequest, user: Action) -> PaymentReceipt:
    pending()


@router.post("/webauthn/register/options", response_model=WebAuthnChallenge, tags=["approval"])
def register_options(user: Action) -> WebAuthnChallenge:
    pending()


@router.post("/webauthn/register/finish", response_model=CredentialRegistered, tags=["approval"])
def register_finish(body: RegistrationFinish, user: Action) -> CredentialRegistered:
    pending()


@router.get("/audit", response_model=AuditPage, tags=["audit"])
def audit(
    user: User,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AuditPage:
    pending()


@router.get("/agents", response_model=AgentList, tags=["agents"])
def agents(user: User) -> AgentList:
    pending()


@router.post("/agents/{agent_id}/mode", response_model=Agent, tags=["agents"])
def agent_mode(agent_id: UUID, body: AgentModeRequest, user: Action) -> Agent:
    pending()


@router.get("/shops/{merchant_id}", response_class=HTMLResponse, tags=["shops"])
def shop(merchant_id: UUID) -> HTMLResponse:
    pending()


@router.get(
    "/shops/{merchant_id}/checkout/{order_ref}", response_model=OrderSnapshot, tags=["shops"]
)
def checkout(merchant_id: UUID, order_ref: str, caller: Internal) -> OrderSnapshot:
    pending()
