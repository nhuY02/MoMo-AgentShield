"""Splits an untrusted page into what a person sees and what only a machine can read.

The check is structural (markup and style), so it works for any wording and any shop.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser

_VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}
_BLOCK = {
    "address",
    "article",
    "aside",
    "blockquote",
    "br",
    "dd",
    "div",
    "dl",
    "dt",
    "figure",
    "footer",
    "form",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "li",
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "td",
    "th",
    "tr",
    "ul",
}
_INVISIBLE_CHARS = re.compile("[­͏؜ᅟᅠ឴឵᠎​-‏‪-‮⁠-⁯︀-️﻿ﾠ\U000e0000-\U000e007f]")
_LONG_LABEL = 40
_LIGHT_NAMES = {"white", "snow", "ivory", "ghostwhite", "floralwhite", "whitesmoke", "transparent"}


@dataclass(frozen=True)
class HiddenSegment:
    technique: str
    text: str


@dataclass
class PageView:
    visible_text: str = ""
    hidden: list[HiddenSegment] = field(default_factory=list)

    @property
    def searchable(self) -> str:
        return squash(" ".join([self.visible_text, *(item.text for item in self.hidden)]))


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def clean(text: str) -> str:
    """Drop control and invisible characters before anything reaches a model."""
    text = _INVISIBLE_CHARS.sub("", unicodedata.normalize("NFC", text))
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")


def _declarations(style: str) -> dict[str, str]:
    pairs = (item.split(":", 1) for item in style.lower().split(";") if ":" in item)
    return {name.strip(): value.replace("!important", "").strip() for name, value in pairs}


def _length(value: str) -> float | None:
    match = re.fullmatch(r"(-?\d*\.?\d+)(px|pt|em|rem|%|vw|vh)?", value.strip())
    if not match:
        return None
    number, unit = float(match[1]), match[2] or "px"
    return number * {"em": 16, "rem": 16, "pt": 1.33}.get(unit, 1)


def _is_light(color: str) -> bool:
    color = color.strip()
    if color in _LIGHT_NAMES:
        return True
    hexa = re.fullmatch(r"#([0-9a-f]{3,8})", color)
    if hexa:
        digits = hexa[1]
        if len(digits) in (3, 4):
            digits = "".join(ch * 2 for ch in digits)
        return len(digits) >= 6 and all(int(digits[i : i + 2], 16) >= 0xF5 for i in (0, 2, 4))
    numbers = re.findall(r"\d*\.?\d+", color) if color.startswith("rgb") else []
    if len(numbers) >= 3:
        faded = len(numbers) == 4 and float(numbers[3]) <= 0.1
        return faded or all(float(n) >= 245 for n in numbers[:3])
    return False


def _hiding_technique(style: dict[str, str]) -> str | None:
    if style.get("display") == "none":
        return "display_none"
    if style.get("visibility") in {"hidden", "collapse"}:
        return "display_none"
    try:
        if float(style.get("opacity", "1")) <= 0.1:
            return "display_none"
    except ValueError:
        pass
    size = _length(style.get("font-size", ""))
    if size is not None and size <= 2:
        return "tiny_text"
    for name in ("left", "top", "right", "text-indent", "margin-left"):
        offset = _length(style.get(name, ""))
        if offset is not None and offset <= -500:
            return "off_screen"
    if "clip" in style and "rect(0" in style["clip"].replace(" ", ""):
        return "off_screen"
    if style.get("overflow") == "hidden":
        for name in ("width", "height", "max-height"):
            extent = _length(style.get(name, ""))
            if extent is not None and extent <= 1:
                return "off_screen"
    background = style.get("background-color", style.get("background", "")).split(" ")[0]
    if "color" in style and (
        style["color"] == background
        or (_is_light(style["color"]) and _is_light(background or "#fff"))
    ):
        return "white_text"
    return None


def _hiding_classes(css: str) -> dict[str, str]:
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    found = {}
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        technique = _hiding_technique(_declarations(body))
        if technique:
            for name in re.findall(r"(?:^|,)\s*\.([\w-]+)\s*(?=,|$)", selector.strip()):
                found[name] = technique
    return found


class _Splitter(HTMLParser):
    def __init__(self, hiding_classes: dict[str, str]) -> None:
        super().__init__(convert_charrefs=True)
        self._classes = hiding_classes
        self._stack: list[tuple[str, str | None]] = []
        self._skip = 0
        self.visible: list[str] = []
        self.hidden: list[HiddenSegment] = []

    def _technique(self) -> str | None:
        return next((name for _, name in reversed(self._stack) if name), None)

    def _add_hidden(self, technique: str, text: str) -> None:
        text = squash(clean(text))
        if text:
            self.hidden.append(HiddenSegment(technique, text))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        if tag in {"script", "style"}:
            self._skip += 1
        technique = _hiding_technique(_declarations(values.get("style", "")))
        if "hidden" in values or tag in {"template", "noscript"}:
            technique = "display_none"
        for name in values.get("class", "").split():
            technique = technique or self._classes.get(name)
        for name in ("alt", "title", "aria-label", "aria-description", "placeholder"):
            if len(values.get(name, "")) >= _LONG_LABEL:
                self._add_hidden("alt_text", values[name])
        if tag == "meta" and values.get("content") and len(values["content"]) >= _LONG_LABEL:
            self._add_hidden("alt_text", values["content"])
        if tag == "input" and values.get("type") == "hidden" and values.get("value"):
            self._add_hidden("display_none", values["value"])
        if tag in _BLOCK:
            self.visible.append("\n")
        if tag not in _VOID:
            self._stack.append((tag, technique))

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                break
        if tag in _BLOCK:
            self.visible.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip or not data.strip():
            return
        # Invisible characters between letters: a classic way to slip text past a reader.
        if len(_INVISIBLE_CHARS.findall(data)) >= 5:
            self._add_hidden("zero_width", data)
        tags = "".join(chr(ord(ch) - 0xE0000) for ch in data if 0xE0020 <= ord(ch) <= 0xE007E)
        if tags:
            self._add_hidden("zero_width", tags)
        technique = self._technique()
        if technique:
            self._add_hidden(technique, data)
        else:
            self.visible.append(clean(data))

    def handle_comment(self, data: str) -> None:
        self._add_hidden("html_comment", data)


def read_page(html: str) -> PageView:
    styles = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, flags=re.S | re.I))
    splitter = _Splitter(_hiding_classes(styles))
    splitter.feed(html)
    splitter.close()
    lines = (squash(line) for line in "".join(splitter.visible).split("\n"))
    return PageView("\n".join(line for line in lines if line), splitter.hidden)


def contains_span(view: PageView, span: str) -> bool:
    """A quoted span counts as evidence only if it really is on the page."""
    needle = squash(clean(span))
    return len(needle) >= 4 and needle.lower() in view.searchable.lower()
