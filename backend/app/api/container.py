"""Composition root: the one place that knows every module."""

import logging
import secrets
from dataclasses import dataclass

from app.approval.service import ApprovalService
from app.assistant.service import AssistantService
from app.checker.service import AICheckerPort
from app.contracts.ports import CheckerPort
from app.core.db import Database
from app.core.security import b64url_decode
from app.core.settings import Settings
from app.lab.service import LabService
from app.llm.factory import DatabaseCache, Models, build_models
from app.mandate.service import MandateService
from app.offers.service import OfferSigner
from app.policy.config import PolicyConfig, load_policy
from app.risk.gateway import Gateway
from app.risk.stub import StubCheckerPort
from app.sessions.service import SessionService
from mockshops.service import ShopService

log = logging.getLogger("agentshield")


@dataclass(frozen=True)
class Services:
    settings: Settings
    policy: PolicyConfig
    db: Database
    sessions: SessionService
    mandates: MandateService
    checker: CheckerPort
    gateway: Gateway
    approvals: ApprovalService
    shops: ShopService
    assistant: AssistantService
    lab: LabService


def _signer(settings: Settings) -> OfferSigner:
    if settings.offer_signing_seed is None:
        log.warning("No offer signing seed configured: offers become void after a restart")
        return OfferSigner(secrets.token_bytes(32))
    seed = b64url_decode(settings.offer_signing_seed.get_secret_value())
    if len(seed) != 32:
        raise ValueError("The offer signing seed must be 32 bytes, base64url")
    return OfferSigner(seed)


def build_services(settings: Settings, models: Models | None = None) -> Services:
    if settings.database_url is None:
        raise ValueError("A database URL is required")
    db = Database(
        settings.database_url.get_secret_value(),
        settings.db_pool_size,
        settings.db_connect_timeout_seconds,
    )
    policy = load_policy(settings.policy_file)
    models = models or build_models(settings)
    cache = DatabaseCache(db) if settings.llm_mode == "provider" else None
    checker: CheckerPort = (
        StubCheckerPort()
        if settings.llm_mode == "stub"
        else AICheckerPort(models, settings, policy, cache)
    )
    signer = _signer(settings)
    shops = ShopService(db)
    sessions = SessionService(db, settings)
    gateway = Gateway(db, settings, policy, signer, checker, shops)
    mandates = MandateService(db, models, settings, policy)
    return Services(
        settings=settings,
        policy=policy,
        db=db,
        sessions=sessions,
        mandates=mandates,
        checker=checker,
        gateway=gateway,
        approvals=ApprovalService(db, settings, signer),
        shops=shops,
        assistant=AssistantService(
            db, models, settings, gateway, shops, sessions, cache, mandates=mandates
        ),
        lab=LabService(db, settings, gateway),
    )
