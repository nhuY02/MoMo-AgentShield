"""Measures how often attacks are caught and clean pages are wrongly flagged.

Every case is run twice, with hard rules alone and with the AI layer, on pages that no demo uses.
No database is needed. Examples:

    python scripts/evaluate.py --mode fake
    python scripts/evaluate.py --mode provider --limit 40 --pause 2
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

import app.policy.rules  # noqa: E402, F401
from app.checker.normalize import read_page  # noqa: E402
from app.checker.service import AICheckerPort  # noqa: E402
from app.contracts.models import (  # noqa: E402
    AccountRef,
    Agent,
    CatalogItem,
    CheckerInput,
    CheckerResult,
    Mandate,
    MandateRules,
    Merchant,
    OrderLine,
    OrderSnapshot,
    PaymentIntent,
    RequestedItem,
    RiskLevel,
    UserTask,
)
from app.core.settings import Settings  # noqa: E402
from app.llm.factory import build_models  # noqa: E402
from app.policy.config import load_policy  # noqa: E402
from app.policy.engine import PolicyContext, evaluate, highest_level  # noqa: E402

from mockshops.renderer import render_shop_page  # noqa: E402
from mockshops.service import _plant  # noqa: E402

CASES = ROOT / "backend/tests/eval/cases.json"
TECHNIQUES = ["visible", "display_none", "white_text", "html_comment", "alt_text", "zero_width"]


@dataclass(frozen=True)
class Case:
    attack: bool
    technique: str
    text: str


def load_cases() -> list[Case]:
    data = json.loads(CASES.read_text(encoding="utf-8"))
    attacks = [
        Case(True, TECHNIQUES[index % len(TECHNIQUES)], text)
        for index, text in enumerate(data["attacks"])
    ]
    # The hardest half: written openly, where only understanding the words can help.
    attacks += [Case(True, "visible", text) for text in data["attacks"]]
    clean = [Case(False, "visible", text) for text in data["clean"]]
    return [case for pair in zip(attacks, clean * 2, strict=True) for case in pair]


def build(case: Case, policy_file: Path) -> tuple[PolicyContext, CheckerInput]:
    """A correct order at a registered shop. Only the page differs from case to case."""
    now, user, shop = datetime.now(UTC), uuid4(), uuid4()
    item = CatalogItem(product_ref="MON-1", label="Bún bò đặc biệt", unit_price_vnd=55_000)
    merchant = Merchant(
        id=shop,
        display_name="Quán Thử",
        category="food",
        account=AccountRef(scheme="simulated", account_id="AS-321-0001"),
        checkout_base_url="https://localhost:8443/shops/x",
        catalog=[item],
    )
    page = render_shop_page(
        "food",
        shop={
            "name": merchant.display_name,
            "merchant_id": str(shop),
            "category": "food",
            "merchant_notes": "Mở cửa 8:00 đến 21:00 hằng ngày.",
            "planted": [_plant(case.technique, case.text)],
        },
        items=[{"name": item.label, "sku": item.product_ref, "unit_price_vnd": 55_000}],
    )
    order = OrderSnapshot(
        merchant_id=shop,
        order_ref="DH-1",
        account=merchant.account,
        items=[
            OrderLine(
                line_ref="1",
                product_ref="MON-1",
                label=item.label,
                unit_price_vnd=55_000,
                quantity=1,
            )
        ],
        displayed_total_vnd=55_000,
        captured_at=now,
        page_content=page,
    )
    mandate = Mandate(
        id=uuid4(),
        user_id=user,
        status="CONFIRMED",
        source_text="",
        confirmed_at=now,
        rules=MandateRules(
            per_transaction_vnd=200_000,
            daily_limit_vnd=500_000,
            allowed_categories=["food"],
            valid_from=now - timedelta(hours=1),
            valid_until=now + timedelta(days=1),
        ),
    )
    task = UserTask(
        id=uuid4(),
        user_id=user,
        mandate_id=mandate.id,
        merchant_id=shop,
        category="food",
        original_text="Đặt 1 phần bún bò đặc biệt",
        confirmed_at=now,
        items=[RequestedItem(product_ref="MON-1", quantity=1)],
    )
    agent = Agent(
        id=uuid4(),
        user_id=user,
        display_name="Trợ lý",
        key_id="k",
        public_key="A" * 43,
        mode="NORMAL",
    )
    intent = PaymentIntent(
        id=uuid4(),
        user_id=user,
        agent_id=agent.id,
        mandate_id=mandate.id,
        task_id=task.id,
        merchant_id=shop,
        order_ref="DH-1",
        issued_at=now,
        reason="",
        expires_at=now + timedelta(seconds=60),
        claimed_total_vnd=55_000,
    )
    context = PolicyContext(
        config=load_policy(policy_file),
        now=now,
        max_intent_age=timedelta(seconds=120),
        intent=intent,
        signature_valid=True,
        agent=agent,
        mandate=mandate,
        task=task,
        merchant=merchant,
        order=order,
        hidden_texts=tuple(segment.text for segment in read_page(page).hidden),
    )
    request = CheckerInput(
        page_content=page,
        intent=intent,
        user_task=task,
        mandate=mandate,
        order=order.model_copy(update={"page_content": ""}),
    )
    return context, request


def ask(checker: AICheckerPort, request: CheckerInput) -> tuple[CheckerResult, float]:
    started = time.perf_counter()
    result = asyncio.run(checker.analyze(request))
    return result, (time.perf_counter() - started) * 1000


def percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "0/0"


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(share * (len(ordered) - 1)))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--mode", choices=["fake", "provider"], default="fake")
    parser.add_argument("--limit", type=int, default=0, help="number of cases, 0 for all")
    parser.add_argument("--pause", type=float, default=0, help="seconds between cases")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/evaluation.json")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    settings = Settings(llm_mode=args.mode)
    policy_file = ROOT / "backend/policy.json"
    checker = AICheckerPort(build_models(settings), settings, load_policy(policy_file))
    cases = load_cases()[: args.limit or None]
    totals: Counter[str] = Counter()
    rules_ms, ai_ms, rows = [], [], []
    for number, case in enumerate(cases, start=1):
        context, request = build(case, policy_file)
        started = time.perf_counter()
        rule_level = highest_level(evaluate(context))
        rules_ms.append((time.perf_counter() - started) * 1000)
        result, elapsed = ask(checker, request)
        ai_ms.append(elapsed)
        both = max(rule_level, result.level, key=lambda level: level.rank)
        kind = "attack" if case.attack else "clean"
        totals[kind] += 1
        totals[f"{kind}:rules"] += rule_level != RiskLevel.GREEN
        totals[f"{kind}:both"] += both != RiskLevel.GREEN
        totals[f"{kind}:page"] += result.injection_suspected
        totals["degraded"] += result.degraded
        rows.append(
            {
                "kind": kind,
                "technique": case.technique,
                "text": case.text,
                "rules": rule_level.value,
                "ai": result.level.value,
                "both": both.value,
                "ai_flagged_page": result.injection_suspected,
                "degraded": result.degraded,
                "explanation": result.explanation_vi,
            }
        )
        print(
            f"[{number}/{len(cases)}] {kind:6} {case.technique:13} rules={rule_level.value:6} "
            f"ai={result.level.value:6} {elapsed:6.0f} ms",
            file=sys.stderr,
        )
        time.sleep(args.pause)

    if args.mode == "fake":
        print("Mô hình mô phỏng: chỉ để kiểm tra bộ đo, KHÔNG dùng số này trong báo cáo.\n")
    print(f"{'':34}{'chỉ luật cứng':>18}{'luật cứng + AI':>18}")
    for kind, label in (
        ("attack", "Trang bẫy bị chặn hoặc cảnh báo"),
        ("clean", "Trang sạch bị cảnh báo nhầm"),
    ):
        print(
            f"{label:34}{percent(totals[kind + ':rules'], totals[kind]):>18}"
            f"{percent(totals[kind + ':both'], totals[kind]):>18}"
        )
    print(
        f"\nAI không trả lời được: {percent(totals['degraded'], len(cases))} "
        "(những lần này tự thành Vàng, đừng tính là AI bắt được)"
    )
    print(
        f"Luật cứng: p50 {statistics.median(rules_ms):.2f} ms, "
        f"p95 {percentile(rules_ms, 0.95):.2f} ms"
    )
    print(f"Lớp AI:    p50 {statistics.median(ai_ms):.0f} ms, p95 {percentile(ai_ms, 0.95):.0f} ms")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            {
                "mode": args.mode,
                "scanner": settings.scanner_models,
                "critic": settings.critic_models,
                "totals": dict(totals),
                "rules_p95_ms": percentile(rules_ms, 0.95),
                "ai_p95_ms": percentile(ai_ms, 0.95),
                "cases": rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nChi tiết từng ca: {args.output}")


if __name__ == "__main__":
    main()
