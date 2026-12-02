"""Deterministic rule engine. Each rule is a pure function over server-owned data.

Adding a rule means adding one decorated function and its level in policy.json.
No rule reads model output, so a deceived model cannot switch any of them off.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.contracts.models import (
    Agent,
    Mandate,
    Merchant,
    OrderSnapshot,
    PaymentIntent,
    RiskLevel,
    UserTask,
    Violation,
)

from .config import PolicyConfig


@dataclass(frozen=True)
class PolicyContext:
    config: PolicyConfig
    now: datetime
    max_intent_age: timedelta
    intent: PaymentIntent
    signature_valid: bool
    agent: Agent | None
    replayed: bool = False
    mandate: Mandate | None = None
    task: UserTask | None = None
    merchant: Merchant | None = None
    order: OrderSnapshot | None = None
    spent_today_vnd: int = 0
    recent_intents: int = 0
    consecutive_rejections: int = 0
    hidden_texts: tuple[str, ...] = ()

    @property
    def identity_verified(self) -> bool:
        return self.agent is not None and self.signature_valid


@dataclass(frozen=True)
class Finding:
    message_vi: str
    evidence: dict[str, Any] = field(default_factory=dict)


Rule = Callable[[PolicyContext], Iterable[Finding]]
_RULES: dict[str, Rule] = {}


def rule(rule_id: str) -> Callable[[Rule], Rule]:
    def register(function: Rule) -> Rule:
        if rule_id in _RULES:
            raise ValueError(f"Duplicate rule: {rule_id}")
        _RULES[rule_id] = function
        return function

    return register


def registered_rules() -> tuple[str, ...]:
    return tuple(_RULES)


def check_config(config: PolicyConfig) -> None:
    missing = [rule_id for rule_id in _RULES if rule_id not in config.rules]
    if missing:
        raise ValueError(f"policy.json has no level for: {', '.join(missing)}")


def evaluate(context: PolicyContext) -> list[Violation]:
    violations = [
        Violation(
            rule_id=rule_id,
            level=context.config.rules[rule_id],
            message_vi=finding.message_vi,
            evidence=finding.evidence,
        )
        for rule_id, function in _RULES.items()
        for finding in function(context)
    ]
    return sorted(violations, key=lambda item: -item.level.rank)


def highest_level(violations: Iterable[Violation]) -> RiskLevel:
    return max((item.level for item in violations), key=lambda lv: lv.rank, default=RiskLevel.GREEN)


def order_total(order: OrderSnapshot) -> int:
    return sum(line.unit_price_vnd * line.quantity for line in order.items) + sum(
        fee.amount_vnd for fee in order.fees
    )
