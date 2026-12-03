"""The only place money moves, and only after a person approves a verified, signed offer."""

import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb
from pydantic import ValidationError
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.agents import service as agents
from app.audit import service as audit
from app.contracts.models import (
    AgentMode,
    ApprovalRequest,
    CredentialRegistered,
    Mandate,
    MandateStatus,
    OfferRejected,
    OfferReview,
    PaymentOffer,
    PaymentReceipt,
    RegistrationFinish,
    SignedPaymentIntent,
    WebAuthnAssertion,
    WebAuthnChallenge,
)
from app.core.db import Connection, Database
from app.core.errors import Problem
from app.core.security import b64url_encode, sha256
from app.core.settings import Settings
from app.core.text import format_vnd
from app.mandate.service import load_mandate
from app.offers import service as offers
from app.registry.service import load_merchant

from .spending import spent_today


class ApprovalService:
    def __init__(self, db: Database, settings: Settings, signer: offers.OfferSigner) -> None:
        self._db, self._settings, self._signer = db, settings, signer

    # --- reading -----------------------------------------------------------------------------

    def review(self, user_id: UUID, offer_id: UUID) -> OfferReview:
        with self._db.transaction() as conn:
            stored = self._load(conn, user_id, offer_id)
            row = conn.execute(
                "SELECT signed_intent FROM agentshield.decisions WHERE offer_id = %s", (offer_id,)
            ).fetchone()
        offer, status = stored.signed.offer, stored.status
        if status == "PENDING" and offer.expires_at <= datetime.now(UTC):
            status = "EXPIRED"
        claimed = None
        if row:
            claimed = SignedPaymentIntent.model_validate(row["signed_intent"]).intent
        return OfferReview(
            verified_payment=stored.signed,
            warnings=stored.warnings,
            status=status,
            claimed_total_vnd=claimed.claimed_total_vnd if claimed else None,
        )

    def _load(
        self, conn: Connection, user_id: UUID, offer_id: UUID, *, lock: bool = False
    ) -> offers.StoredOffer:
        try:
            stored = offers.load_offer(conn, offer_id, user_id, lock=lock)
            intact = stored is None or self._signer.verify(stored.signed)
        except ValidationError:  # altered so badly that it is no longer an offer at all
            intact = False
        if not intact:
            raise Problem(409, "BAD_SIGNATURE", "Chữ ký của đề nghị không hợp lệ, không thể duyệt.")
        if stored is None:
            raise Problem(404, "NOT_FOUND", "Không tìm thấy đề nghị thanh toán.")
        return stored

    # --- approving ---------------------------------------------------------------------------

    def approve(self, user_id: UUID, offer_id: UUID, request: ApprovalRequest) -> PaymentReceipt:
        now = datetime.now(UTC)
        with self._db.transaction() as conn:
            # Same lock order as revoking (mandate, then offer), so the two can never deadlock.
            mandate_id = self._load(conn, user_id, offer_id).signed.offer.mandate_id
            mandate = load_mandate(conn, mandate_id, lock=True)
            stored = self._load(conn, user_id, offer_id, lock=True)
            offer = stored.signed.offer
            self._still_open(stored.status, offer, now)
            if request.offer_digest != offers.digest(offer):
                raise Problem(409, "STALE_SCREEN", "Nội dung đã thay đổi, bạn mở lại giúp mình.")
            self._still_permitted(conn, offer, mandate, now)
            method = self._step_up(conn, offer, request, now)
            receipt = self._execute(conn, offer, now)
            audit.append(
                conn,
                user_id=user_id,
                actor="user",
                event="OFFER_APPROVED",
                resource_id=offer.id,
                data={
                    "total_vnd": offer.total_vnd,
                    "merchant": offer.merchant_display_name,
                    "method": method,
                    "nonce": str(offer.nonce),
                },
            )
        return receipt

    def _still_open(self, status: str, offer: PaymentOffer, now: datetime) -> None:
        messages = {
            "EXECUTED": "Đề nghị này đã được dùng. Mỗi đề nghị chỉ trả tiền được một lần.",
            "REVOKED": "Bạn đã thu hồi quyền nên đề nghị này không còn hiệu lực.",
            "REJECTED": "Bạn đã từ chối đề nghị này.",
            "EXPIRED": "Đề nghị đã hết hạn.",
        }
        if status != "PENDING":
            raise Problem(409, f"OFFER_{status}", messages[status])
        if offer.expires_at <= now:
            raise Problem(409, "OFFER_EXPIRED", messages["EXPIRED"])

    def _still_permitted(
        self, conn: Connection, offer: PaymentOffer, mandate: Mandate | None, now: datetime
    ) -> None:
        """Everything that could have changed since the offer was signed is checked again."""
        if mandate is None or mandate.status != MandateStatus.CONFIRMED:
            raise Problem(409, "OFFER_REVOKED", "Giấy ủy quyền không còn hiệu lực.")
        if not mandate.rules.valid_from <= now < mandate.rules.valid_until:
            raise Problem(409, "MANDATE_EXPIRED", "Giấy ủy quyền đã hết hạn.")
        agent = agents.load_agent(conn, offer.agent_id)
        if agent is None or agent.mode == AgentMode.DISABLED:
            raise Problem(409, "AGENT_DISABLED", "Trợ lý này đã bị khóa.")
        merchant = load_merchant(conn, offer.merchant_id)
        prices = (
            {item.product_ref: item.unit_price_vnd for item in merchant.catalog} if merchant else {}
        )
        fees = {fee.fee_ref: fee.amount_vnd for fee in merchant.allowed_fees} if merchant else {}
        unchanged = (
            merchant is not None
            and merchant.active
            and merchant.account == offer.account
            and all(prices.get(item.product_ref) == item.unit_price_vnd for item in offer.items)
            and all(fees.get(fee.fee_ref) == fee.amount_vnd for fee in offer.fees)
        )
        if not unchanged:
            raise Problem(
                409, "MERCHANT_CHANGED", "Thông tin cửa hàng vừa thay đổi, bạn đặt lại nhé."
            )
        if offer.approval_method == "USER_CONFIRMATION":
            # Lock the user's wallet row before reading spent_today so concurrent approvals
            # cannot race past the daily limit under one-tap confirmation.
            conn.execute(
                "SELECT id FROM agentshield.users WHERE id = %s FOR UPDATE",
                (offer.user_id,),
            )
            zone = ZoneInfo(self._settings.daily_timezone)
            spent = spent_today(conn, offer.user_id, now, zone)
            if spent + offer.total_vnd > mandate.rules.daily_limit_vnd:
                raise Problem(
                    409, "DAILY_LIMIT", "Đơn này làm bạn vượt hạn mức ngày, bạn đặt lại để xem kỹ."
                )

    def _step_up(
        self, conn: Connection, offer: PaymentOffer, request: ApprovalRequest, now: datetime
    ) -> str:
        if request.credential is not None and request.challenge_id is not None:
            self._verify_assertion(conn, offer, request.challenge_id, request.credential, now)
            return "WEBAUTHN"
        if offer.approval_method == "USER_CONFIRMATION":
            return "ONE_TAP"
        if request.typed_total_vnd is None:
            raise Problem(
                403,
                "STEP_UP_REQUIRED",
                "Giao dịch này cần xác thực thêm: vân tay, khuôn mặt, hoặc gõ lại số tiền.",
            )
        if request.typed_total_vnd != offer.total_vnd:
            raise Problem(
                403,
                "WRONG_AMOUNT",
                f"Số tiền bạn gõ không khớp. Đơn này là {format_vnd(offer.total_vnd)}.",
            )
        return "TYPED_AMOUNT"

    def _execute(self, conn: Connection, offer: PaymentOffer, now: datetime) -> PaymentReceipt:
        used = conn.execute(
            "UPDATE agentshield.nonces SET used_at = %s WHERE nonce = %s AND offer_id = %s "
            "AND used_at IS NULL AND expires_at > %s RETURNING nonce",
            (now, offer.nonce, offer.id, now),
        ).fetchone()
        if used is None:
            raise Problem(409, "REPLAY_NONCE", "Đề nghị này đã được dùng hoặc đã hết hạn.")
        wallet = conn.execute(
            "UPDATE agentshield.users SET balance_vnd = balance_vnd - %s "
            "WHERE id = %s AND balance_vnd >= %s RETURNING balance_vnd",
            (offer.total_vnd, offer.user_id, offer.total_vnd),
        ).fetchone()
        if wallet is None:
            raise Problem(409, "NOT_ENOUGH_MONEY", "Số dư ví không đủ.")
        receipt_id = uuid4()
        conn.execute(
            "INSERT INTO agentshield.spend_ledger (id, offer_id, user_id, mandate_id, total_vnd, "
            "balance_after_vnd, executed_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                receipt_id,
                offer.id,
                offer.user_id,
                offer.mandate_id,
                offer.total_vnd,
                wallet["balance_vnd"],
                now,
            ),
        )
        offers.set_status(conn, offer.id, "EXECUTED")
        return PaymentReceipt(
            id=receipt_id,
            offer_id=offer.id,
            total_vnd=offer.total_vnd,
            balance_vnd=wallet["balance_vnd"],
            executed_at=now,
        )

    def reject(self, user_id: UUID, offer_id: UUID) -> OfferRejected:
        with self._db.transaction() as conn:
            stored = self._load(conn, user_id, offer_id, lock=True)
            if stored.status != "PENDING":
                raise Problem(409, f"OFFER_{stored.status}", "Đề nghị này đã được xử lý.")
            offers.set_status(conn, offer_id, "REJECTED")
            audit.append(
                conn,
                user_id=user_id,
                actor="user",
                event="OFFER_REJECTED",
                resource_id=offer_id,
                data={"total_vnd": stored.signed.offer.total_vnd},
            )
        return OfferRejected(offer_id=offer_id)

    # --- WebAuthn ----------------------------------------------------------------------------

    def _new_challenge(
        self, conn: Connection, user_id: UUID, purpose: str, offer: PaymentOffer | None
    ) -> tuple[UUID, bytes, datetime]:
        challenge_id = uuid4()
        expires = datetime.now(UTC) + timedelta(
            seconds=self._settings.webauthn_challenge_ttl_seconds
        )
        digest = offers.digest(offer) if offer else None
        # The authenticator signs a value derived from this exact offer: amount and payee included.
        challenge = sha256(f"agentshield:webauthn:{purpose}:{digest}:{secrets.token_hex(32)}")
        conn.execute(
            "INSERT INTO agentshield.webauthn_challenges "
            "(id, user_id, offer_id, purpose, challenge, offer_digest, expires_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                challenge_id,
                user_id,
                offer.id if offer else None,
                purpose,
                challenge,
                digest,
                expires,
            ),
        )
        return challenge_id, challenge, expires

    def _use_challenge(
        self, conn: Connection, user_id: UUID, challenge_id: UUID, purpose: str, now: datetime
    ) -> dict[str, Any]:
        row = conn.execute(
            "UPDATE agentshield.webauthn_challenges SET used_at = %s "
            "WHERE id = %s AND user_id = %s AND purpose = %s "
            "AND used_at IS NULL AND expires_at > %s "
            "RETURNING challenge, offer_id, offer_digest",
            (now, challenge_id, user_id, purpose, now),
        ).fetchone()
        if row is None:
            raise Problem(409, "CHALLENGE_EXPIRED", "Phiên xác thực đã hết hạn, bạn thử lại nhé.")
        return row

    def _credentials(self, conn: Connection, user_id: UUID) -> list[PublicKeyCredentialDescriptor]:
        rows = conn.execute(
            "SELECT credential_id FROM agentshield.webauthn_credentials WHERE user_id = %s",
            (user_id,),
        ).fetchall()
        return [PublicKeyCredentialDescriptor(id=bytes(row["credential_id"])) for row in rows]

    def registration_options(self, user_id: UUID, display_name: str) -> WebAuthnChallenge:
        with self._db.transaction() as conn:
            challenge_id, challenge, expires = self._new_challenge(conn, user_id, "REGISTER", None)
            options = generate_registration_options(
                rp_id=self._settings.webauthn_rp_id,
                rp_name="AgentShield",
                user_id=user_id.bytes,
                user_name=display_name,
                user_display_name=display_name,
                challenge=challenge,
                authenticator_selection=AuthenticatorSelectionCriteria(
                    user_verification=UserVerificationRequirement.REQUIRED,
                    resident_key=ResidentKeyRequirement.DISCOURAGED,
                ),
                exclude_credentials=self._credentials(conn, user_id),
            )
        return WebAuthnChallenge(
            challenge_id=challenge_id,
            public_key=json.loads(options_to_json(options)),
            expires_at=expires,
        )

    def registration_finish(
        self, user_id: UUID, request: RegistrationFinish
    ) -> CredentialRegistered:
        with self._db.transaction() as conn:
            row = self._use_challenge(
                conn, user_id, request.challenge_id, "REGISTER", datetime.now(UTC)
            )
            try:
                verified = verify_registration_response(
                    credential=request.credential.model_dump(mode="json", exclude_none=True),
                    expected_challenge=bytes(row["challenge"]),
                    expected_rp_id=self._settings.webauthn_rp_id,
                    expected_origin=self._settings.webauthn_origin,
                    require_user_verification=True,
                )
            except WebAuthnException as exc:
                raise Problem(400, "WEBAUTHN_FAILED", "Không đăng ký được thiết bị này.") from exc
            conn.execute(
                "INSERT INTO agentshield.webauthn_credentials "
                "(credential_id, user_id, public_key, sign_count, transports) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    verified.credential_id,
                    user_id,
                    verified.credential_public_key,
                    verified.sign_count,
                    Jsonb(request.credential.response.transports),
                ),
            )
            audit.append(conn, user_id=user_id, actor="user", event="DEVICE_REGISTERED")
        return CredentialRegistered(credential_id=b64url_encode(verified.credential_id))

    def approval_challenge(self, user_id: UUID, offer_id: UUID) -> WebAuthnChallenge:
        with self._db.transaction() as conn:
            stored = self._load(conn, user_id, offer_id)
            self._still_open(stored.status, stored.signed.offer, datetime.now(UTC))
            credentials = self._credentials(conn, user_id)
            if not credentials:
                raise Problem(409, "NO_DEVICE", "Bạn chưa đăng ký vân tay hoặc khuôn mặt.")
            challenge_id, challenge, expires = self._new_challenge(
                conn, user_id, "APPROVE", stored.signed.offer
            )
            options = generate_authentication_options(
                rp_id=self._settings.webauthn_rp_id,
                challenge=challenge,
                allow_credentials=credentials,
                user_verification=UserVerificationRequirement.REQUIRED,
            )
        return WebAuthnChallenge(
            challenge_id=challenge_id,
            public_key=json.loads(options_to_json(options)),
            expires_at=expires,
        )

    def _verify_assertion(
        self,
        conn: Connection,
        offer: PaymentOffer,
        challenge_id: UUID,
        credential: WebAuthnAssertion,
        now: datetime,
    ) -> None:
        row = self._use_challenge(conn, offer.user_id, challenge_id, "APPROVE", now)
        if row["offer_id"] != offer.id or row["offer_digest"] != offers.digest(offer):
            raise Problem(409, "WRONG_OFFER", "Xác thực này thuộc về một đề nghị khác.")
        known = conn.execute(
            "SELECT public_key, sign_count FROM agentshield.webauthn_credentials "
            "WHERE credential_id = decode(%s, 'base64') AND user_id = %s",
            (_padded(credential.rawId), offer.user_id),
        ).fetchone()
        if known is None:
            raise Problem(403, "UNKNOWN_DEVICE", "Thiết bị này chưa được đăng ký.")
        try:
            verified = verify_authentication_response(
                credential=credential.model_dump(mode="json", exclude_none=True),
                expected_challenge=bytes(row["challenge"]),
                expected_rp_id=self._settings.webauthn_rp_id,
                expected_origin=self._settings.webauthn_origin,
                credential_public_key=bytes(known["public_key"]),
                credential_current_sign_count=known["sign_count"],
                require_user_verification=True,
            )
        except WebAuthnException as exc:
            raise Problem(403, "WEBAUTHN_FAILED", "Xác thực không thành công.") from exc
        conn.execute(
            "UPDATE agentshield.webauthn_credentials SET sign_count = %s WHERE credential_id = %s",
            (verified.new_sign_count, verified.credential_id),
        )


def _padded(value: str) -> str:
    return value.replace("-", "+").replace("_", "/") + "=" * (-len(value) % 4)
