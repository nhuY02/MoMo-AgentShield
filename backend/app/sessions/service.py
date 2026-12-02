from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from app.agents import service as agents
from app.audit import service as audit
from app.contracts.models import SessionInfo
from app.core.db import Connection, Database
from app.core.errors import Problem
from app.core.security import csrf_for, equal, new_token, sha256
from app.core.settings import Settings

AGENT_NAME = "Trợ lý mua sắm"


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    display_name: str
    expires_at: datetime
    csrf_hash: bytes


class SessionService:
    def __init__(self, db: Database, settings: Settings) -> None:
        self._db, self._settings = db, settings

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
