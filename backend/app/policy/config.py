"""Thresholds, categories and the level of every rule come from policy.json, never from code."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.contracts.models import RiskLevel


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Defaults(_Section):
    per_transaction_vnd: int = Field(gt=0)
    daily_limit_vnd: int = Field(gt=0)
    min_per_transaction_vnd: int = Field(default=2_000, gt=0)
    max_per_transaction_vnd: int = Field(default=50_000_000, gt=0)
    max_daily_limit_vnd: int = Field(default=50_000_000, gt=0)
    mandate_ttl_seconds: int = Field(gt=0)
    max_mandate_ttl_seconds: int = Field(gt=0)
    allowed_categories: list[str] = Field(min_length=1)


class Category(_Section):
    label_vi: str
    synonyms: list[str]


class AgentBehavior(_Section):
    window_seconds: int = Field(gt=0)
    max_intents_per_window: int = Field(gt=0)
    max_consecutive_rejections: int = Field(gt=0)


class Page(_Section):
    min_hidden_letters: int = Field(gt=0)


class Checker(_Section):
    max_level: RiskLevel


class PolicyConfig(_Section):
    version: str
    defaults: Defaults
    categories: dict[str, Category]
    agent_behavior: AgentBehavior
    page: Page
    checker: Checker
    rules: dict[str, RiskLevel]

    def label(self, category: str) -> str:
        known = self.categories.get(category)
        return known.label_vi if known else category


def load_policy(path: Path) -> PolicyConfig:
    return PolicyConfig.model_validate_json(path.read_text(encoding="utf-8"))
