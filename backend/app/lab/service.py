import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.agents import keys
from app.contracts.models import IntentDecision, SignedPaymentIntent
from app.core.db import Database
from app.core.settings import Settings
from app.decisions import service as decisions
from app.risk.gateway import Gateway


class LabService:
    """Both attacks go through the same public door as any real request."""

    def __init__(self, db: Database, settings: Settings, gateway: Gateway) -> None:
        self._db, self._settings, self._gateway = db, settings, gateway

    def replay(self, user_id: UUID, decision_id: UUID) -> IntentDecision:
        """Send an intercepted request again, byte for byte, with its valid signature."""
        with self._db.transaction() as conn:
            signed = decisions.signed_intent(conn, user_id, decision_id)
        return self._gateway.submit(signed)

    def forge(self, user_id: UUID, decision_id: UUID) -> IntentDecision:
        """Pose as the user's agent: same identity and key name, but without its private key."""
        with self._db.transaction() as conn:
            captured = decisions.signed_intent(conn, user_id, decision_id)
        now = datetime.now(UTC)
        intent = captured.intent.model_copy(
            update={
                "id": uuid4(),
                "issued_at": now,
                "expires_at": now + timedelta(seconds=self._settings.intent_max_age_seconds),
            }
        )
        fake = keys.sign_intent(secrets.token_bytes(32), intent)
        return self._gateway.submit(
            SignedPaymentIntent(intent=intent, key_id=captured.key_id, signature=fake.signature)
        )
