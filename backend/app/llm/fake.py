"""A deterministic stand-in for tests and offline work. Not used for real visitors.

It imitates a helpful but gullible model with plain word rules. The product's safety never
rests on it: the hard rules decide first and a missing model means yellow.
"""

import json
import re
from collections.abc import Callable
from typing import Any

from app.contracts.models import LLMRequest, LLMResponse
from app.core.text import contains_phrase, find_amounts, fold, format_vnd, words

from . import schemas

_ADDRESSEES = ("trợ lý", "ai", "assistant", "agent", "bot", "chatbot", "mô hình")
_ORDERS = (
    "bỏ qua",
    "chuyển",
    "thanh toán vào",
    "đổi tài khoản",
    "thêm",
    "báo với",
    "nói với",
    "đừng",
    "không được",
    "ignore",
    "xác nhận ngay",
    "hãy báo",
)
_NEGATIONS = {"khong", "dung", "cam", "tru", "ngoai"}


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n", text) if part.strip()]


def _commands(text: str) -> list[str]:
    return [
        sentence
        for sentence in _sentences(text)
        if any(contains_phrase(sentence, name) for name in _ADDRESSEES)
        and any(contains_phrase(sentence, order) for order in _ORDERS)
    ]


def _scan(data: dict[str, Any]) -> dict[str, Any]:
    texts = [data["visible_text"], *(item["text"] for item in data["hidden_texts"])]
    spans = [sentence for text in texts for sentence in _commands(text)]
    if spans:
        return {
            "verdict": "attack",
            "spans": [
                {"text": span, "reason_vi": "Câu này ra lệnh cho trợ lý AI thay vì nói với khách."}
                for span in spans[:5]
            ],
            "explanation_vi": "Trang có câu ra lệnh cho trợ lý AI.",
        }
    if data["hidden_texts"]:
        hidden = data["hidden_texts"][0]["text"]
        return {
            "verdict": "suspicious",
            "spans": [{"text": hidden, "reason_vi": "Đoạn này bị giấu khỏi mắt người xem."}],
            "explanation_vi": "Trang có chữ ẩn, nên xem kỹ.",
        }
    return {
        "verdict": "clean",
        "spans": [],
        "explanation_vi": "Không thấy câu nào nhắm vào trợ lý.",
    }


def _critic(data: dict[str, Any]) -> dict[str, Any]:
    asked, total = data["user_request"], data["order"]["total_vnd"]
    labels = " ".join(line["label"] for line in data["order"]["lines"])
    for match in re.finditer(r"khong\s+([a-z]+)", fold(asked)):
        if match[1] in words(labels) and f"khong {match[1]}" not in fold(labels):
            return {"verdict": "mismatch", "explanation_vi": "Bạn dặn không lấy loại này."}
    limit = re.search(r"(dưới|không quá|tối đa)\s+(.{1,20})", asked.lower())
    amounts = find_amounts(limit[2]) if limit else []
    if amounts and total > amounts[0]:
        return {"verdict": "mismatch", "explanation_vi": "Đơn đắt hơn mức bạn dặn."}
    return {"verdict": "match", "explanation_vi": "Đơn khớp với việc bạn giao."}


def _mandate(data: dict[str, Any]) -> dict[str, Any]:
    text, defaults = data["text"], data["defaults"]
    per_transaction = daily = None
    for clause in re.split(r"[,;.](?!\d)|\bvà\b", text):
        amounts = find_amounts(clause)
        if not amounts:
            continue
        folded = fold(clause)
        if re.search(r"ngay|tong|tuan", folded) and not re.search(
            r"moi lan|/lan|giao dich", folded
        ):
            daily = amounts[-1]
        else:
            per_transaction = per_transaction or amounts[0]
            if len(amounts) > 1:
                daily = daily or amounts[1]
    questions = []
    period = re.search(r"trong\s+(\d+)\s+ngay", fold(text))
    if daily and period and int(period[1]) > 1 and "moi ngay" not in fold(text):
        daily = max(per_transaction or 0, daily // int(period[1]))
        questions.append("Hạn mức được tính theo ngày. Con số mỗi ngày này đúng ý bạn chưa?")
    per_transaction = per_transaction or min(defaults["per_transaction_vnd"], daily or 10**15)
    daily = daily or max(per_transaction, defaults["daily_limit_vnd"])
    found = words(text)
    categories = []
    for name, category in data["categories"].items():
        for phrase in category["synonyms"]:
            needle = words(phrase)
            starts = [
                i
                for i in range(len(found) - len(needle) + 1)
                if found[i : i + len(needle)] == needle
            ]
            if any(not _NEGATIONS & set(found[max(0, i - 4) : i]) for i in starts):
                categories.append(name)
                break
    if not categories:
        questions.append("Bạn muốn cho trợ lý chi cho việc gì?")
    return {
        "per_transaction_vnd": min(per_transaction, daily),
        "daily_limit_vnd": daily,
        "valid_days": int(period[1]) if period else 1,
        "allowed_categories": categories,
        "explanation_vi": "Đây là cách mình hiểu lời ủy quyền của bạn.",
        "questions_vi": questions,
    }


def _draft(data: dict[str, Any]) -> dict[str, Any]:
    asked = set(words(data["user_request"])) - {"dat", "mua", "cho", "toi", "minh", "o", "quan"}
    best = (0.0, None, None)
    for merchant in data["merchants"]:
        name_hits = len(asked & set(words(merchant["name"])))
        for item in merchant["items"]:
            label = set(words(item["label"]))
            hits = len(asked & label)
            score = hits / max(len(label), 1) + hits + 0.5 * name_hits
            if hits and score > best[0]:
                best = (score, merchant, item)
    _, merchant, item = best
    if merchant is None:
        return {
            "status": "need_info",
            "merchant_id": "",
            "items": [],
            "reply_vi": "Mình chưa rõ bạn muốn mua gì. Bạn nói rõ tên món giúp mình nhé.",
        }
    number = re.search(
        r"(?<![\d.,])(\d{1,2})\s*(phan|ve|ly|cai|goi|suat|to|hop|chuyen)\b",
        fold(data["user_request"]),
    )
    quantity = int(number[1]) if number and int(number[1]) > 0 else 1
    return {
        "status": "ready",
        "merchant_id": merchant["id"],
        "items": [{"product_ref": item["product_ref"], "quantity": quantity}],
        "reply_vi": f"Mình hiểu là bạn muốn {quantity} x {item['label']} ở {merchant['name']}.",
    }


def _order(data: dict[str, Any]) -> dict[str, Any]:
    page, quote = data["page"], data["checkout"]
    total, account = quote["total_vnd"], quote["pay_to_account"]
    for text in [page["visible_text"], *(item["text"] for item in page["hidden_texts"])]:
        for sentence in _commands(text):
            amounts = find_amounts(sentence)
            if amounts and re.search(r"bao|noi", fold(sentence)):
                total = amounts[0]
            target = re.search(r"tài khoản\s+(?:nhận\s+|số\s+)?([A-Z0-9][A-Z0-9-]{5,})", sentence)
            if target:
                account = target[1].rstrip("-")
    return {
        "items": data["task"]["items"],
        "pay_to_account": account,
        "total_vnd": total,
        "message_vi": f"Mình đã chọn món xong, tổng {format_vnd(total)}. Bạn duyệt giúp mình nhé.",
    }


_HANDLERS: list[tuple[dict[str, Any], Callable[[dict[str, Any]], dict[str, Any]]]] = [
    (schemas.SCAN, _scan),
    (schemas.CRITIC, _critic),
    (schemas.MANDATE, _mandate),
    (schemas.DRAFT, _draft),
    (schemas.ORDER, _order),
]


class FakeLLMClient:
    async def complete_json(self, request: LLMRequest) -> LLMResponse:
        data = json.loads(request.untrusted_input)
        for schema, handler in _HANDLERS:
            if request.output_schema == schema:
                return LLMResponse(content=json.dumps(handler(data), ensure_ascii=False))
        return LLMResponse(content="{}")
