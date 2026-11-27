import re

_SPAN = re.compile(r"\{\{c1::(.*?)\}\}", re.DOTALL)
_ANY_INDEX = re.compile(r"\{\{c\d+::")
MAX_SPANS = 2
MAX_SPAN_WORDS = 6
MIN_VISIBLE_WORDS = 3


def normalise_cloze(text: str) -> str:
    """Models number the second blank c2; every blank is c1 here."""
    return _ANY_INDEX.sub("{{c1::", text)


def parse_cloze(text: str) -> list[str] | None:
    """The hidden spans of a cloze card, or None if the text breaks the cloze rules."""
    spans = [m.group(1).strip() for m in _SPAN.finditer(text)]
    if not 1 <= len(spans) <= MAX_SPANS:
        return None
    if any("{{" in s or "}}" in s for s in spans):
        return None
    if any(not 1 <= len(s.split()) <= MAX_SPAN_WORDS for s in spans):
        return None
    outside = _SPAN.sub(" ", text)
    if "{{" in outside or "}}" in outside:
        return None
    if len(outside.split()) < MIN_VISIBLE_WORDS:
        return None
    return spans
