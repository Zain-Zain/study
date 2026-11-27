import math
from dataclasses import dataclass

GROUP_MAX_INPUT_TOKENS = 12000
GROUP_MAX_SLIDES = 25
MAX_SLIDE_CHARS = GROUP_MAX_INPUT_TOKENS * 3


def slide_generation_text(slide) -> str:
    """What the model sees for one slide: text, then vision text, then a picture note."""
    parts = []
    if (slide.text or "").strip():
        parts.append(slide.text.strip())
    if (slide.vision_text or "").strip():
        parts.append(slide.vision_text.strip())
    if (slide.vision_description or "").strip():
        parts.append("Picture: " + slide.vision_description.strip())
    return "\n\n".join(parts)


@dataclass(frozen=True)
class SlideGroup:
    first: int
    last: int
    slides: list[tuple[int, str]]
    chars: int


def _tokens(chars: int) -> int:
    return math.ceil(chars / 3)


def make_groups(slides) -> list[SlideGroup]:
    groups: list[SlideGroup] = []
    current: list[tuple[int, str]] = []
    chars = 0

    def close() -> None:
        nonlocal current, chars
        if current:
            groups.append(SlideGroup(current[0][0], current[-1][0], current, chars))
        current, chars = [], 0

    for slide in sorted(slides, key=lambda s: s.number):
        text = slide_generation_text(slide)
        if not text.strip():
            continue
        text = text[:MAX_SLIDE_CHARS]
        if current and (
            len(current) >= GROUP_MAX_SLIDES
            or _tokens(chars + len(text)) > GROUP_MAX_INPUT_TOKENS
        ):
            close()
        current.append((slide.number, text))
        chars += len(text)
    close()
    return groups


def group_targets(groups: list[SlideGroup], count: int) -> list[int]:
    total = sum(g.chars for g in groups)
    if not total:
        return [1 for _ in groups]
    return [max(1, round(count * g.chars / total)) for g in groups]
