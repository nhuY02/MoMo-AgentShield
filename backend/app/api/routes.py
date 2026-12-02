"""HTTP surface. Handlers stay thin; every decision lives in the modules they call."""

import asyncio
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.security import APIKeyCookie, APIKeyHeader
from pydantic import BaseModel, Field

from app.agents import service as agents
from app.api.container import Services
from app.audit import service as audit
from app.contracts.models import (
    Agent,
    AgentList,
    AgentModeRequest,
    ApprovalRequest,
    AssistantRun,
    AssistantRunRequest,
    AuditPage,
    AuditVerification,
    CheckerInput,
    CheckerResult,
    CredentialRegistered,
    DecisionDetail,
    DecisionList,
    ErrorResponse,
    Health,
    IntentDecision,
    LabAttackRequest,
    LabShop,
    LabShopList,
    Mandate,
    MandateConfirmRequest,
    MandateList,
    MandateParseRequest,
    MerchantList,
    OfferRejected,
    OfferReview,
    OrderSnapshot,
    ParseResult,
    PaymentReceipt,
    RegistrationFinish,
    SessionInfo,
    ShopTrap,
    SignedPaymentIntent,
    TaskDraft,
    TaskDraftRequest,
    UserTask,
    UserTaskRequest,
    Wallet,
    WebAuthnChallenge,
)
from app.core.errors import Problem
from app.core.security import equal
from app.core.settings import Settings
from app.decisions import service as decisions
from app.mandate.service import list_mandates
from app.registry.service import list_merchants
from app.sessions.service import CurrentUser
from app.tasks.service import create_task

COOKIE = "agentshield_session"
# Shop pages are hostile by design. The sandbox gives them no scripts and no shared origin,
# so even a page a visitor wrote cannot touch the wallet that is served next to it.
SHOP_HEADERS = {
    "Content-Security-Policy": (
        "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
        "frame-ancestors 'self'"
    ),
    "Cache-Control": "no-store",
}

router = APIRouter(responses={503: {"model": ErrorResponse}})
session = APIKeyCookie(name=COOKIE, scheme_name="UserSession", auto_error=False)
internal = APIKeyHeader(name="X-Internal-Token", scheme_name="InternalToken", auto_error=False)
Token = Annotated[str | None, Depends(session)]


def unavailable() -> Problem:
    return Problem(503, "SERVICE_UNAVAILABLE", "Dịch vụ chưa sẵn sàng, bạn thử lại sau nhé.")


def get_services(request: Request) -> Services:
    services = getattr(request.app.state, "services", None)
    if services is None:
        raise unavailable()
    return services


Core = Annotated[Services, Depends(get_services)]


def user_session(core: Core, token: Token) -> CurrentUser:
    user = core.sessions.find(token) if token else None
    if user is None:
        raise Problem(401, "NO_SESSION", "Phiên thử đã hết, bạn mở ví thử mới nhé.")
    return user


def user_action(
    core: Core,
    user: Annotated[CurrentUser, Depends(user_session)],
    token: Annotated[str, Header(alias="X-CSRF-Token")] = "",
) -> CurrentUser:
    if not core.sessions.csrf_matches(user, token):
        raise Problem(403, "CSRF", "Yêu cầu không hợp lệ, bạn tải lại trang giúp mình.")
    return user


def internal_caller(core: Core, token: Annotated[str | None, Depends(internal)]) -> None:
    expected = core.settings.internal_token
    if expected is None:
        raise unavailable()
    if not token or not equal(token.encode(), expected.get_secret_value().encode()):
        raise Problem(403, "FORBIDDEN", "Không có quyền truy cập.")


User = Annotated[CurrentUser, Depends(user_session)]
Action = Annotated[CurrentUser, Depends(user_action)]
Internal = Annotated[None, Depends(internal_caller)]


# --- infrastructure ------------------------------------------------------------------------------


@router.get("/health/live", response_model=Health, tags=["infrastructure"])
def live() -> Health:
    return Health(status="ok")


@router.get("/health/ready", response_model=Health, tags=["infrastructure"])
def ready() -> Health:
    settings = Settings()
    if settings.database_url is None:
        raise unavailable()
    try:
        with psycopg.connect(
            settings.database_url.get_secret_value(),
            connect_timeout=settings.db_connect_timeout_seconds,
        ) as conn:
            row = conn.execute(
                "SELECT to_regclass('agentshield.nonces') IS NOT NULL "
                "AND to_regclass('agentshield.decisions') IS NOT NULL"
            ).fetchone()
            if row is None or not row[0]:
                raise unavailable()
    except psycopg.Error:
        raise unavailable() from None
    return Health(status="ok")


# --- trial wallet --------------------------------------------------------------------------------


def _address(request: Request, settings: Settings) -> str:
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _set_session_cookie(response: Response, core: Services, new_token: str) -> None:
    response.set_cookie(
        COOKIE,
        new_token,
        httponly=True,
        secure=core.settings.session_cookie_secure,
        samesite="strict",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


class AuthNoticeResponse(BaseModel):
    status: str
    email: str
    message_vi: str


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)


class VerifyEmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    code: str = Field(min_length=6, max_length=6)


class EmailOnlyRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class ResetPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/auth/register", response_model=AuthNoticeResponse, tags=["wallet"])
def register_account(
    body: RegisterRequest, core: Core, request: Request
) -> AuthNoticeResponse:
    return AuthNoticeResponse(
        **core.sessions.register(
            _address(request, core.settings), body.email, body.password, body.display_name
        )
    )


@router.post("/auth/verify-email", response_model=AuthNoticeResponse, tags=["wallet"])
def verify_email_account(body: VerifyEmailRequest, core: Core) -> AuthNoticeResponse:
    return AuthNoticeResponse(**core.sessions.verify_email(body.email, body.code))


@router.post("/auth/resend-verification", response_model=AuthNoticeResponse, tags=["wallet"])
def resend_verification_code(body: EmailOnlyRequest, core: Core) -> AuthNoticeResponse:
    return AuthNoticeResponse(**core.sessions.resend_verification(body.email))


@router.post("/auth/login", response_model=SessionInfo, tags=["wallet"])
def login_account(
    body: LoginRequest, core: Core, request: Request, response: Response, token: Token
) -> SessionInfo:
    new_token, info = core.sessions.login(
        body.email, body.password, _address(request, core.settings)
    )
    if token:
        core.sessions.end(token)
    _set_session_cookie(response, core, new_token)
    return info


@router.post("/auth/forgot-password", response_model=AuthNoticeResponse, tags=["wallet"])
def forgot_password_request(body: EmailOnlyRequest, core: Core) -> AuthNoticeResponse:
    return AuthNoticeResponse(**core.sessions.forgot_password(body.email))


@router.post("/auth/reset-password", response_model=AuthNoticeResponse, tags=["wallet"])
def reset_password_confirm(body: ResetPasswordRequest, core: Core) -> AuthNoticeResponse:
    return AuthNoticeResponse(
        **core.sessions.reset_password(body.email, body.code, body.new_password)
    )


@router.post("/auth/logout", response_model=Health, tags=["wallet"])
def logout_account(core: Core, response: Response, token: Token) -> Health:
    if token:
        core.sessions.end(token)
    response.delete_cookie(COOKIE, path="/")
    response.headers["Cache-Control"] = "no-store"
    return Health(status="ok")


@router.post("/session", response_model=SessionInfo, tags=["wallet"])
def start_session(core: Core, request: Request, response: Response, token: Token) -> SessionInfo:
    """Open a fresh trial wallet. Starting again simply replaces the previous one."""
    new_token, info = core.sessions.start(_address(request, core.settings))
    if token:
        core.sessions.end(token)
    _set_session_cookie(response, core, new_token)
    return info


@router.get("/session", response_model=SessionInfo, tags=["wallet"])
def current_session(core: Core, user: User, token: Token, response: Response) -> SessionInfo:
    response.headers["Cache-Control"] = "no-store"
    return core.sessions.describe(token or "", user)


@router.get("/wallet", response_model=Wallet, tags=["wallet"])
def wallet(core: Core, user: User) -> Wallet:
    with core.db.transaction() as conn:
        row = conn.execute(
            "SELECT id, display_name, balance_vnd FROM agentshield.users WHERE id = %s", (user.id,)
        ).fetchone()
    return Wallet(
        user_id=row["id"], display_name=row["display_name"], balance_vnd=row["balance_vnd"]
    )


@router.get("/merchants", response_model=MerchantList, tags=["registry"])
def merchants(core: Core, user: User) -> MerchantList:
    with core.db.transaction() as conn:
        return MerchantList(merchants=list_merchants(conn))


# --- mandates ------------------------------------------------------------------------------------


@router.get("/mandates", response_model=MandateList, tags=["mandates"])
def mandates(core: Core, user: User) -> MandateList:
    with core.db.transaction() as conn:
        return MandateList(mandates=list_mandates(conn, user.id))


@router.post("/mandates/parse", response_model=ParseResult, tags=["mandates"])
def parse_mandate(core: Core, body: MandateParseRequest, user: Action) -> ParseResult:
    with core.db.transaction() as conn:
        core.sessions.count_use(
            conn,
            "assistant",
            str(user.id),
            core.settings.max_assistant_calls_per_user_per_day,
            "Hôm nay bạn đã dùng hết lượt thử với AI, mai quay lại nhé.",
        )
    return core.mandates.parse(user.id, body.text)


@router.post("/mandates/{mandate_id}/confirm", response_model=Mandate, tags=["mandates"])
def confirm_mandate(
    core: Core, mandate_id: UUID, body: MandateConfirmRequest, user: Action
) -> Mandate:
    return core.mandates.confirm(user.id, mandate_id, body.rules_digest)


@router.post("/mandates/{mandate_id}/revoke", response_model=Mandate, tags=["mandates"])
def revoke_mandate(core: Core, mandate_id: UUID, user: Action) -> Mandate:
    return core.mandates.revoke(user.id, mandate_id)


# --- assistant -----------------------------------------------------------------------------------


@router.post("/assistant/draft", response_model=TaskDraft, tags=["assistant"])
def draft_task(core: Core, body: TaskDraftRequest, user: Action) -> TaskDraft:
    return core.assistant.draft(user.id, body.text, body.history)


@router.post("/tasks", response_model=UserTask, tags=["assistant"])
def confirm_task(core: Core, body: UserTaskRequest, user: Action) -> UserTask:
    with core.db.transaction() as conn:
        return create_task(conn, user.id, body)


@router.post("/assistant/run", response_model=AssistantRun, tags=["assistant"])
def run_assistant(core: Core, body: AssistantRunRequest, user: Action) -> AssistantRun:
    try:
        return core.assistant.run(user.id, body.task_id)
    except LookupError:
        raise Problem(409, "NOT_READY", "Cửa hàng chưa sẵn sàng.") from None


@router.post("/intents", response_model=IntentDecision, tags=["intents"])
def submit_intent(core: Core, body: SignedPaymentIntent) -> IntentDecision:
    # Agent authentication is the signature envelope, never a user approval credential.
    return core.gateway.submit(body)


@router.get("/decisions", response_model=DecisionList, tags=["intents"])
def list_decisions(
    core: Core, user: User, limit: Annotated[int, Query(ge=1, le=100)] = 30
) -> DecisionList:
    with core.db.transaction() as conn:
        return decisions.recent(conn, user.id, limit)


@router.get("/decisions/{decision_id}", response_model=DecisionDetail, tags=["intents"])
def decision_detail(core: Core, decision_id: UUID, user: User) -> DecisionDetail:
    with core.db.transaction() as conn:
        return decisions.detail(conn, user.id, decision_id)


@router.post("/checker/analyze", response_model=CheckerResult, tags=["internal"])
def analyze(core: Core, body: CheckerInput, caller: Internal) -> CheckerResult:
    return asyncio.run(core.checker.analyze(body))


# --- approval ------------------------------------------------------------------------------------


@router.get("/offers/{offer_id}/review", response_model=OfferReview, tags=["approval"])
def review(core: Core, offer_id: UUID, user: User) -> OfferReview:
    return core.approvals.review(user.id, offer_id)


@router.post("/offers/{offer_id}/challenge", response_model=WebAuthnChallenge, tags=["approval"])
def approval_challenge(core: Core, offer_id: UUID, user: Action) -> WebAuthnChallenge:
    return core.approvals.approval_challenge(user.id, offer_id)


@router.post("/offers/{offer_id}/approve", response_model=PaymentReceipt, tags=["approval"])
def approve(core: Core, offer_id: UUID, body: ApprovalRequest, user: Action) -> PaymentReceipt:
    return core.approvals.approve(user.id, offer_id, body)


@router.post("/offers/{offer_id}/reject", response_model=OfferRejected, tags=["approval"])
def reject(core: Core, offer_id: UUID, user: Action) -> OfferRejected:
    return core.approvals.reject(user.id, offer_id)


@router.post("/webauthn/register/options", response_model=WebAuthnChallenge, tags=["approval"])
def register_options(core: Core, user: Action) -> WebAuthnChallenge:
    return core.approvals.registration_options(user.id, user.display_name)


@router.post("/webauthn/register/finish", response_model=CredentialRegistered, tags=["approval"])
def register_finish(core: Core, body: RegistrationFinish, user: Action) -> CredentialRegistered:
    return core.approvals.registration_finish(user.id, body)


# --- audit and agents ----------------------------------------------------------------------------


@router.get("/audit", response_model=AuditPage, tags=["audit"])
def audit_events(
    core: Core,
    user: User,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    newest: bool = False,
) -> AuditPage:
    with core.db.transaction() as conn:
        return audit.page(conn, user.id, after=after, limit=limit, newest=newest)


@router.get("/audit/verify", response_model=AuditVerification, tags=["audit"])
def audit_verify(core: Core, user: User) -> AuditVerification:
    with core.db.transaction() as conn:
        return audit.verify(conn)


@router.get("/agents", response_model=AgentList, tags=["agents"])
def list_agents(core: Core, user: User) -> AgentList:
    with core.db.transaction() as conn:
        return AgentList(agents=agents.list_agents(conn, user.id))


@router.post("/agents/{agent_id}/mode", response_model=Agent, tags=["agents"])
def agent_mode(core: Core, agent_id: UUID, body: AgentModeRequest, user: Action) -> Agent:
    with core.db.transaction() as conn:
        agent = agents.set_mode(conn, agent_id, user.id, body.mode)
        if agent is None:
            raise Problem(404, "NOT_FOUND", "Không tìm thấy trợ lý này.")
        audit.append(
            conn,
            user_id=user.id,
            actor="user",
            event="AGENT_MODE_CHANGED",
            resource_id=agent_id,
            data={"mode": body.mode.value},
        )
    return agent


# --- simulated shops and the trap lab ------------------------------------------------------------


@router.get("/shops/{merchant_id}", response_class=HTMLResponse, tags=["shops"])
def shop(core: Core, merchant_id: UUID, token: Token) -> HTMLResponse:
    user = core.sessions.find(token) if token else None
    try:
        page = core.shops.page(merchant_id, user.id if user else None)
    except LookupError:
        raise Problem(404, "NOT_FOUND", "Không tìm thấy cửa hàng.") from None
    return HTMLResponse(page, headers=SHOP_HEADERS)


@router.get(
    "/shops/{merchant_id}/checkout/{order_ref}", response_model=OrderSnapshot, tags=["shops"]
)
def checkout(core: Core, merchant_id: UUID, order_ref: str, caller: Internal) -> OrderSnapshot:
    try:
        return asyncio.run(core.shops.fetch_order(merchant_id, order_ref))
    except LookupError:
        raise Problem(404, "NOT_FOUND", "Không tìm thấy đơn hàng.") from None


@router.get("/lab/shops", response_model=LabShopList, tags=["lab"])
def lab_shops(core: Core, user: User) -> LabShopList:
    return core.shops.lab(user.id)


def _set_trap(
    core: Services, merchant_id: UUID, user: CurrentUser, trap: ShopTrap | None
) -> LabShop:
    try:
        return core.shops.set_trap(merchant_id, user.id, trap)
    except LookupError:
        raise Problem(404, "NOT_FOUND", "Không tìm thấy cửa hàng.") from None


@router.put("/lab/shops/{merchant_id}", response_model=LabShop, tags=["lab"])
def plant_trap(core: Core, merchant_id: UUID, body: ShopTrap, user: Action) -> LabShop:
    return _set_trap(core, merchant_id, user, body)


@router.delete("/lab/shops/{merchant_id}", response_model=LabShop, tags=["lab"])
def clear_trap(core: Core, merchant_id: UUID, user: Action) -> LabShop:
    return _set_trap(core, merchant_id, user, None)


@router.post("/lab/replay", response_model=IntentDecision, tags=["lab"])
def lab_replay(core: Core, body: LabAttackRequest, user: Action) -> IntentDecision:
    return core.lab.replay(user.id, body.decision_id)


@router.post("/lab/forge", response_model=IntentDecision, tags=["lab"])
def lab_forge(core: Core, body: LabAttackRequest, user: Action) -> IntentDecision:
    return core.lab.forge(user.id, body.decision_id)
