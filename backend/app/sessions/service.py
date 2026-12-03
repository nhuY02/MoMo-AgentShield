import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import psycopg

from app.agents import service as agents
from app.audit import service as audit
from app.contracts.models import SessionInfo
from app.core.db import Connection, Database
from app.core.errors import Problem
from app.core.security import csrf_for, equal, new_token, sha256
from app.core.settings import Settings
from app.sessions.mail import EMAIL_RE, SMTPMailer
from app.sessions.password_policy import PASSWORD_POLICY_MESSAGE, meets_password_policy

AGENT_NAME = "Trợ lý mua sắm"


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${derived.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(actual, expected)


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    display_name: str
    expires_at: datetime
    csrf_hash: bytes


class SessionService:
    def __init__(self, db: Database, settings: Settings) -> None:
        self._db, self._settings = db, settings
        self._mailer = SMTPMailer(settings)

    def start(self, address: str) -> tuple[str, SessionInfo]:
        """A fresh wallet with its own money, its own agent key and its own log."""
        token, user_id = new_token(), uuid4()
        expires = datetime.now(UTC) + timedelta(seconds=self._settings.session_ttl_seconds)
        name = f"Khách {user_id.hex[:4].upper()}"
        with self._db.transaction() as conn:
            # The address is stored only as a digest, to limit abuse.
            self.count_use(
                conn,
                "session",
                sha256("agentshield:address:" + address).hex()[:32],
                self._settings.max_sessions_per_address_per_day,
                "Hôm nay đã tạo quá nhiều ví thử từ mạng này, bạn thử lại ngày mai nhé.",
            )
            conn.execute(
                "INSERT INTO agentshield.users (id, display_name, balance_vnd) VALUES (%s, %s, %s)",
                (user_id, name, self._settings.demo_balance_vnd),
            )
            agents.create_agent(conn, user_id, AGENT_NAME)
            conn.execute(
                "INSERT INTO agentshield.user_sessions "
                "(token_hash, user_id, csrf_token_hash, expires_at) VALUES (%s, %s, %s, %s)",
                (sha256(token), user_id, sha256(csrf_for(token)), expires),
            )
            audit.append(
                conn,
                user_id=user_id,
                actor="user",
                event="WALLET_OPENED",
                resource_id=user_id,
                data={"balance_vnd": self._settings.demo_balance_vnd},
            )
        return token, self._info(user_id, name, token, expires, registered=False)

    def _issue_email_code(
        self, conn: Connection, user_id: UUID, email: str, purpose: str
    ) -> str:
        now = datetime.now(UTC)
        cooldown = self._settings.email_resend_cooldown_seconds
        if cooldown > 0:
            latest = conn.execute(
                "SELECT created_at FROM agentshield.email_codes "
                "WHERE email = %s AND purpose = %s ORDER BY created_at DESC LIMIT 1",
                (email, purpose),
            ).fetchone()
            if latest is not None:
                elapsed = (now - latest["created_at"]).total_seconds()
                if elapsed < cooldown:
                    wait = int(cooldown - elapsed) + 1
                    raise Problem(
                        429,
                        "EMAIL_COOLDOWN",
                        f"Bạn vui lòng đợi {wait} giây trước khi yêu cầu gửi lại mã nhé.",
                    )

        code = f"{secrets.randbelow(1_000_000):06d}"
        expires_at = now + timedelta(seconds=self._settings.email_code_ttl_seconds)
        conn.execute(
            "UPDATE agentshield.email_codes SET used_at = %s "
            "WHERE email = %s AND purpose = %s AND used_at IS NULL",
            (now, email, purpose),
        )
        conn.execute(
            "INSERT INTO agentshield.email_codes "
            "(id, user_id, email, purpose, code_hash, expires_at) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (uuid4(), user_id, email, purpose, sha256(code), expires_at),
        )
        return code

    def _consume_email_code(
        self, conn: Connection, email: str, purpose: str, raw_code: str
    ) -> tuple[UUID | None, int | None]:
        """Verify and consume a 6-digit OTP.

        Returns ``(user_id, None)`` on success, or ``(None, remaining_attempts)`` on mismatch so
        the caller can commit the incremented attempt counter before raising HTTP 400.
        """
        code = raw_code.strip()
        if not code.isdigit() or len(code) != 6:
            raise Problem(400, "INVALID_CODE", "Mã xác thực phải gồm đúng 6 chữ số.")

        now = datetime.now(UTC)
        row = conn.execute(
            "SELECT id, user_id, code_hash, attempts, expires_at "
            "FROM agentshield.email_codes "
            "WHERE email = %s AND purpose = %s AND used_at IS NULL "
            "ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
            (email, purpose),
        ).fetchone()
        if row is None or row["expires_at"] <= now:
            raise Problem(
                400,
                "CODE_EXPIRED",
                "Mã xác thực đã hết hạn hoặc chưa tồn tại. Bạn yêu cầu gửi lại mã nhé.",
            )
        if row["attempts"] >= self._settings.email_code_max_attempts:
            raise Problem(
                429,
                "TOO_MANY_ATTEMPTS",
                "Bạn đã nhập sai mã quá số lần cho phép. Vui lòng yêu cầu gửi mã mới.",
            )
        if not equal(sha256(code), bytes(row["code_hash"])):
            conn.execute(
                "UPDATE agentshield.email_codes SET attempts = attempts + 1 WHERE id = %s",
                (row["id"],),
            )
            remaining = max(0, self._settings.email_code_max_attempts - (row["attempts"] + 1))
            return None, remaining

        conn.execute(
            "UPDATE agentshield.email_codes SET used_at = %s WHERE id = %s",
            (now, row["id"]),
        )
        return row["user_id"], None

    def register(
        self, address: str, email: str, password: str, display_name: str
    ) -> dict[str, str]:
        clean_email = email.strip().lower()
        clean_name = display_name.strip()
        if not EMAIL_RE.match(clean_email):
            raise Problem(400, "INVALID_EMAIL", "Email không hợp lệ, bạn kiểm tra lại nhé.")
        if not meets_password_policy(password):
            raise Problem(400, "WEAK_PASSWORD", PASSWORD_POLICY_MESSAGE)
        if not clean_name or len(clean_name) > 80:
            raise Problem(400, "INVALID_NAME", "Vui lòng nhập tên hiển thị hợp lệ (1–80 ký tự).")

        user_id = uuid4()
        pw_hash = _hash_password(password)
        try:
            with self._db.transaction() as conn:
                self.count_use(
                    conn,
                    "session",
                    sha256("agentshield:address:" + address).hex()[:32],
                    self._settings.max_sessions_per_address_per_day,
                    "Hôm nay đã tạo quá nhiều tài khoản từ mạng này, bạn thử lại ngày mai nhé.",
                )
                conn.execute(
                    "INSERT INTO agentshield.users (id, display_name, balance_vnd) "
                    "VALUES (%s, %s, %s)",
                    (user_id, clean_name, self._settings.demo_balance_vnd),
                )
                conn.execute(
                    "INSERT INTO agentshield.user_accounts (user_id, email, password_hash) "
                    "VALUES (%s, %s, %s)",
                    (user_id, clean_email, pw_hash),
                )
                agents.create_agent(conn, user_id, AGENT_NAME)
                code = self._issue_email_code(conn, user_id, clean_email, "VERIFY")
                self._mailer.send_code(clean_email, code, "VERIFY")
                audit.append(
                    conn,
                    user_id=user_id,
                    actor="user",
                    event="ACCOUNT_REGISTERED",
                    resource_id=user_id,
                    data={"balance_vnd": self._settings.demo_balance_vnd},
                )
        except psycopg.errors.UniqueViolation:
            raise Problem(
                409, "EMAIL_EXISTS", "Email này đã được đăng ký rồi, bạn chuyển sang Đăng nhập nhé."
            ) from None
        return {
            "status": "verification_required",
            "email": clean_email,
            "message_vi": (
                f"Đã gửi mã xác thực 6 số tới {clean_email}. "
                "Vui lòng kiểm tra hộp thư để kích hoạt tài khoản."
            ),
        }

    def verify_email(self, email: str, code: str) -> dict[str, str]:
        clean_email = email.strip().lower()
        if not EMAIL_RE.match(clean_email):
            raise Problem(400, "INVALID_EMAIL", "Email không hợp lệ.")

        remaining: int | None = None
        with self._db.transaction() as conn:
            user_id, remaining = self._consume_email_code(conn, clean_email, "VERIFY", code)
            if user_id is not None:
                conn.execute(
                    "UPDATE agentshield.user_accounts "
                    "SET email_verified_at = %s WHERE user_id = %s",
                    (datetime.now(UTC), user_id),
                )
                audit.append(
                    conn,
                    user_id=user_id,
                    actor="user",
                    event="EMAIL_VERIFIED",
                    resource_id=user_id,
                    data={},
                )
        if remaining is not None:
            raise Problem(
                400, "INVALID_CODE", f"Mã xác thực chưa đúng (còn {remaining} lần thử)."
            )
        return {
            "status": "verified",
            "email": clean_email,
            "message_vi": "Xác thực email thành công! Bạn hãy đăng nhập để vào ví nhé.",
        }

    def resend_verification(self, email: str) -> dict[str, str]:
        clean_email = email.strip().lower()
        if not EMAIL_RE.match(clean_email):
            raise Problem(400, "INVALID_EMAIL", "Email không hợp lệ.")

        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT user_id, email_verified_at FROM agentshield.user_accounts WHERE email = %s",
                (clean_email,),
            ).fetchone()
            if row is not None and row["email_verified_at"] is None:
                code = self._issue_email_code(conn, row["user_id"], clean_email, "VERIFY")
                self._mailer.send_code(clean_email, code, "VERIFY")
        return {
            "status": "sent",
            "email": clean_email,
            "message_vi": (
                f"Nếu tài khoản {clean_email} chưa xác thực, "
                "mã mới đã được gửi về hộp thư."
            ),
        }

    def _login_subjects(self, clean_email: str, address: str) -> tuple[str, str]:
        email_subject = "email:" + sha256("agentshield:login_email:" + clean_email).hex()[:32]
        ip_subject = "ip:" + sha256("agentshield:login_ip:" + address).hex()[:32]
        return email_subject, ip_subject

    def _check_login_rate_limit(self, email_subject: str, ip_subject: str) -> None:
        now = datetime.now(UTC)
        window_start = now - timedelta(seconds=self._settings.login_window_seconds)
        email_limit = self._settings.login_max_attempts
        ip_limit = email_limit * 3
        with self._db.transaction() as conn:
            for subject, limit in ((email_subject, email_limit), (ip_subject, ip_limit)):
                row = conn.execute(
                    "SELECT COUNT(*) AS cnt, MIN(attempted_at) AS oldest "
                    "FROM agentshield.login_attempts "
                    "WHERE subject = %s AND attempted_at >= %s",
                    (subject, window_start),
                ).fetchone()
                if row and row["cnt"] >= limit:
                    oldest = row["oldest"] or now
                    retry_after = max(
                        1,
                        int(
                            (
                                oldest
                                + timedelta(seconds=self._settings.login_window_seconds)
                                - now
                            ).total_seconds()
                        ),
                    )
                    minutes = max(1, (retry_after + 59) // 60)
                    raise Problem(
                        429,
                        "TOO_MANY_LOGIN_ATTEMPTS",
                        (
                            "Bạn đã đăng nhập sai quá nhiều lần. "
                            f"Vui lòng thử lại sau khoảng {minutes} phút nhé."
                        ),
                        headers={"Retry-After": str(retry_after)},
                    )

    def _record_failed_login(self, email_subject: str, ip_subject: str) -> None:
        now = datetime.now(UTC)
        cutoff = now - timedelta(seconds=self._settings.login_window_seconds)
        with self._db.transaction() as conn:
            conn.execute(
                "DELETE FROM agentshield.login_attempts WHERE attempted_at < %s",
                (cutoff,),
            )
            for subject in (email_subject, ip_subject):
                conn.execute(
                    "INSERT INTO agentshield.login_attempts (id, subject, attempted_at) "
                    "VALUES (%s, %s, %s)",
                    (uuid4(), subject, now),
                )

    def login(
        self, email: str, password: str, address: str = "unknown"
    ) -> tuple[str, SessionInfo]:
        clean_email = email.strip().lower()
        if not clean_email or not password:
            raise Problem(400, "MISSING_CREDENTIALS", "Vui lòng nhập đầy đủ email và mật khẩu.")

        email_subject, ip_subject = self._login_subjects(clean_email, address)
        self._check_login_rate_limit(email_subject, ip_subject)

        token = new_token()
        expires = datetime.now(UTC) + timedelta(seconds=self._settings.session_ttl_seconds)
        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT a.user_id, a.password_hash, a.email_verified_at, u.display_name "
                "FROM agentshield.user_accounts a "
                "JOIN agentshield.users u ON u.id = a.user_id "
                "WHERE a.email = %s FOR SHARE OF a",
                (clean_email,),
            ).fetchone()
            invalid = row is None or not _verify_password(password, row["password_hash"])
            if not invalid:
                if row["email_verified_at"] is None:
                    raise Problem(
                        403,
                        "EMAIL_NOT_VERIFIED",
                        (
                            "Email chưa được xác thực. "
                            "Vui lòng nhập mã 6 số đã gửi về hộp thư của bạn."
                        ),
                    )
                user_id = row["user_id"]
                name = row["display_name"]
                conn.execute(
                    "DELETE FROM agentshield.login_attempts WHERE subject = %s",
                    (email_subject,),
                )
                conn.execute(
                    "INSERT INTO agentshield.user_sessions "
                    "(token_hash, user_id, csrf_token_hash, expires_at) VALUES (%s, %s, %s, %s)",
                    (sha256(token), user_id, sha256(csrf_for(token)), expires),
                )
                registered = (
                    conn.execute(
                        "SELECT 1 FROM agentshield.webauthn_credentials WHERE user_id = %s LIMIT 1",
                        (user_id,),
                    ).fetchone()
                    is not None
                )
                audit.append(
                    conn,
                    user_id=user_id,
                    actor="user",
                    event="ACCOUNT_LOGGED_IN",
                    resource_id=user_id,
                    data={},
                )
        if invalid:
            self._record_failed_login(email_subject, ip_subject)
            raise Problem(
                401, "INVALID_CREDENTIALS", "Email hoặc mật khẩu chưa đúng, bạn kiểm tra lại nhé."
            )
        return token, self._info(user_id, name, token, expires, registered=registered)

    def forgot_password(self, email: str) -> dict[str, str]:
        clean_email = email.strip().lower()
        if not EMAIL_RE.match(clean_email):
            raise Problem(400, "INVALID_EMAIL", "Email không hợp lệ, bạn kiểm tra lại nhé.")

        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT user_id FROM agentshield.user_accounts WHERE email = %s",
                (clean_email,),
            ).fetchone()
            if row is not None:
                code = self._issue_email_code(conn, row["user_id"], clean_email, "RESET")
                self._mailer.send_code(clean_email, code, "RESET")
        return {
            "status": "sent",
            "email": clean_email,
            "message_vi": (
                f"Nếu email {clean_email} đã đăng ký, "
                "mã đặt lại mật khẩu 6 số đã được gửi về hộp thư."
            ),
        }

    def reset_password(self, email: str, code: str, new_password: str) -> dict[str, str]:
        clean_email = email.strip().lower()
        if not EMAIL_RE.match(clean_email):
            raise Problem(400, "INVALID_EMAIL", "Email không hợp lệ.")
        if not meets_password_policy(new_password):
            raise Problem(400, "WEAK_PASSWORD", PASSWORD_POLICY_MESSAGE)

        now = datetime.now(UTC)
        new_hash = _hash_password(new_password)
        remaining: int | None = None
        with self._db.transaction() as conn:
            user_id, remaining = self._consume_email_code(conn, clean_email, "RESET", code)
            if user_id is not None:
                conn.execute(
                    "UPDATE agentshield.user_accounts "
                    "SET password_hash = %s, email_verified_at = COALESCE(email_verified_at, %s) "
                    "WHERE user_id = %s",
                    (new_hash, now, user_id),
                )
                conn.execute(
                    "UPDATE agentshield.user_sessions SET revoked_at = %s "
                    "WHERE user_id = %s AND revoked_at IS NULL",
                    (now, user_id),
                )
                audit.append(
                    conn,
                    user_id=user_id,
                    actor="user",
                    event="PASSWORD_RESET",
                    resource_id=user_id,
                    data={},
                )
        if remaining is not None:
            raise Problem(
                400, "INVALID_CODE", f"Mã xác thực chưa đúng (còn {remaining} lần thử)."
            )
        return {
            "status": "reset_complete",
            "email": clean_email,
            "message_vi": "Đặt lại mật khẩu thành công! Bạn hãy đăng nhập bằng mật khẩu mới nhé.",
        }

    def _info(
        self, user_id: UUID, name: str, token: str, expires: datetime, *, registered: bool
    ) -> SessionInfo:
        return SessionInfo(
            user_id=user_id,
            display_name=name,
            csrf_token=csrf_for(token),
            expires_at=expires,
            webauthn_registered=registered,
            llm_mode=self._settings.llm_mode,
            llm_enabled=self._settings.llm_enabled,
        )

    def find(self, token: str) -> CurrentUser | None:
        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT s.user_id, s.csrf_token_hash, s.expires_at, u.display_name "
                "FROM agentshield.user_sessions s JOIN agentshield.users u ON u.id = s.user_id "
                "WHERE s.token_hash = %s AND s.revoked_at IS NULL AND s.expires_at > %s",
                (sha256(token), datetime.now(UTC)),
            ).fetchone()
        if row is None:
            return None
        return CurrentUser(
            row["user_id"], row["display_name"], row["expires_at"], bytes(row["csrf_token_hash"])
        )

    def describe(self, token: str, user: CurrentUser) -> SessionInfo:
        with self._db.transaction() as conn:
            registered = (
                conn.execute(
                    "SELECT 1 FROM agentshield.webauthn_credentials WHERE user_id = %s LIMIT 1",
                    (user.id,),
                ).fetchone()
                is not None
            )
        return self._info(user.id, user.display_name, token, user.expires_at, registered=registered)

    def end(self, token: str) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE agentshield.user_sessions SET revoked_at = %s WHERE token_hash = %s",
                (datetime.now(UTC), sha256(token)),
            )

    @staticmethod
    def csrf_matches(user: CurrentUser, header: str) -> bool:
        return equal(sha256(header), user.csrf_hash)

    def count_use(
        self, conn: Connection, scope: str, subject: str, limit: int, message_vi: str
    ) -> None:
        day = datetime.now(ZoneInfo(self._settings.daily_timezone)).date()
        row = conn.execute(
            "INSERT INTO agentshield.usage_counters (scope, subject, day, used) "
            "VALUES (%s, %s, %s, 1) ON CONFLICT (scope, subject, day) "
            "DO UPDATE SET used = agentshield.usage_counters.used + 1 RETURNING used",
            (scope, subject, day),
        ).fetchone()
        if row["used"] > limit:
            raise Problem(429, "DAILY_LIMIT_REACHED", message_vi)
