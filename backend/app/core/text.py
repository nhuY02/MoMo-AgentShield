"""Vietnamese money and text helpers shared by rules, mandates and the simulated model."""

import re
import unicodedata


def format_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + "đ"


def fold(text: str) -> str:
    """Lower-case without diacritics, for comparing what people type."""
    lowered = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(ch for ch in lowered if unicodedata.category(ch) != "Mn")


_UNITS = {
    "k": 1_000,
    "nghin": 1_000,
    "ngan": 1_000,
    "tr": 1_000_000,
    "trieu": 1_000_000,
    "cu": 1_000_000,
}
_AMOUNT = re.compile(
    r"(?P<half>\bnua)\s+(?P<half_unit>trieu|cu)\b"
    r"|(?<![\d.,])(?P<number>\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*"
    r"(?:(?P<unit>k|nghin|ngan|trieu|tr|cu)(?P<tail>\d{1,2})?)?\s*(?P<currency>dong|vnd|d)?"
    r"(?![a-z0-9])"
)


def find_amounts(text: str, minimum: int = 1_000) -> list[int]:
    """Money amounts as people write them: 500k, 1tr5, 2 củ, nửa triệu, 150.000đ."""
    found = []
    for match in _AMOUNT.finditer(fold(text)):
        if match["half"]:
            found.append(_UNITS[match["half_unit"]] // 2)
            continue
        raw, unit, tail = match["number"], match["unit"], match["tail"]
        grouped = re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw) is not None
        value = float(re.sub(r"[.,]", "", raw)) if grouped else float(raw.replace(",", "."))
        if unit:
            amount = round(value * _UNITS[unit])
            if tail:
                amount += round(int(tail) * _UNITS[unit] / 10 ** len(tail))
        elif grouped or match["currency"] or value >= minimum:
            amount = round(value)
        else:
            continue
        if amount >= minimum:
            found.append(amount)
    return found


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(text))


def contains_phrase(text: str, phrase: str) -> bool:
    """Whole-word match, so a short word never matches inside a longer one."""
    haystack, needle = words(text), words(phrase)
    size = len(needle)
    return size > 0 and any(
        haystack[start : start + size] == needle for start in range(len(haystack) - size + 1)
    )
