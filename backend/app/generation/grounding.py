import re
from dataclasses import dataclass
from typing import Literal

from app.generation.cloze import normalise_cloze, parse_cloze
from app.generation.groups import SlideGroup
from app.generation.prompts import GenCards, GenQuiz, GenSummary

SUPPORT_MIN_OVERLAP = 0.5
DUPLICATE_JACCARD = 0.8
MAX_FRONT = 2000
MAX_BACK = 4000

STOPWORDS = frozenset(
    [
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "which",
        "what",
        "when",
        "where",
        "who",
        "whom",
        "whose",
        "why",
        "how",
        "have",
        "has",
        "had",
        "having",
        "been",
        "being",
        "does",
        "did",
        "doing",
        "done",
        "but",
        "not",
        "nor",
        "yet",
        "can",
        "could",
        "will",
        "would",
        "shall",
        "should",
        "may",
        "might",
        "must",
        "its",
        "their",
        "there",
        "these",
        "those",
        "them",
        "they",
        "then",
        "than",
        "thus",
        "such",
        "into",
        "onto",
        "over",
        "under",
        "about",
        "above",
        "below",
        "after",
        "before",
        "between",
        "through",
        "during",
        "without",
        "within",
        "also",
        "any",
        "all",
        "each",
        "every",
        "both",
        "either",
        "neither",
        "some",
        "most",
        "more",
        "less",
        "much",
        "many",
        "few",
        "other",
        "another",
        "only",
        "own",
        "same",
        "very",
        "just",
        "via",
        "per",
        "our",
        "your",
        "his",
        "her",
        "she",
        "him",
        "you",
        "ours",
        "out",
        "off",
        "too",
        "use",
        "used",
        "using",
        "uses",
        "one",
        "two",
        "ever",
        "even",
        "still",
        "here",
        "once",
        "because",
        "while",
        "upon",
        "against",
        "among",
        "across",
        "along",
        "is",
        "it",
        "be",
        "as",
        "at",
        "by",
        "in",
        "of",
        "on",
        "or",
        "to",
        "an",
        "if",
        "so",
        "no",
        "up",
        "we",
        "us",
        "do",
        "he",
        "me",
        "my",
        "am",
    ]
)

_TOKEN = re.compile(r"[a-z0-9]+")


def content_words(text: str) -> set[str]:
    return {
        t for t in _TOKEN.findall(text.lower()) if len(t) >= 3 and t not in STOPWORDS
    }


def support_for(
    answer_text: str, cited_texts: list[str]
) -> Literal["supported", "weak"]:
    words = content_words(answer_text)
    if not words:
        return "supported"
    source = content_words(" ".join(cited_texts))
    overlap = len(words & source) / len(words)
    return "supported" if overlap >= SUPPORT_MIN_OVERLAP else "weak"


def valid_citations(slides: list[int], group: SlideGroup) -> list[int]:
    numbers = {n for n, _ in group.slides}
    out: list[int] = []
    for s in slides:
        if s in numbers and s not in out:
            out.append(s)
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def is_duplicate(front: str, existing_fronts: list[str]) -> bool:
    words = content_words(front)
    if not words:
        return False
    return any(
        _jaccard(words, content_words(e)) >= DUPLICATE_JACCARD for e in existing_fronts
    )


@dataclass(frozen=True)
class CardDraft:
    type: Literal["qa", "cloze"]
    front: str
    back: str
    source_slides: list[int]
    support: Literal["supported", "weak"]


@dataclass(frozen=True)
class QuestionDraft:
    stem: str
    options: list[str]
    correct_index: int
    explanation: str
    difficulty: str
    source_slides: list[int]
    support: Literal["supported", "weak"]


@dataclass
class DropCounts:
    citation: int = 0
    cloze: int = 0
    duplicate: int = 0
    shape: int = 0
    unsupported: int = 0


def _cited_texts(slides: list[int], group: SlideGroup) -> list[str]:
    by_number = dict(group.slides)
    return [by_number[n] for n in slides]


def check_cards(
    gen: GenCards, group: SlideGroup, existing_fronts: list[str]
) -> tuple[list[CardDraft], DropCounts]:
    drops = DropCounts()
    kept: list[CardDraft] = []
    fronts = list(existing_fronts)
    for c in gen.cards:
        front, back = normalise_cloze(c.front.strip()), c.back.strip()
        if (
            not front
            or len(front) > MAX_FRONT
            or len(back) > MAX_BACK
            or (c.kind == "qa" and not back)
        ):
            drops.shape += 1
            continue
        spans: list[str] | None = None
        if c.kind == "cloze":
            spans = parse_cloze(front)
            if spans is None:
                drops.cloze += 1
                continue
        cites = valid_citations(c.slides, group)
        if not cites:
            drops.citation += 1
            continue
        if is_duplicate(front, fronts):
            drops.duplicate += 1
            continue
        fronts.append(front)
        answer = back if spans is None else " ".join(spans)
        kept.append(
            CardDraft(
                c.kind,
                front,
                back,
                cites,
                support_for(answer, _cited_texts(cites, group)),
            )
        )
    return kept, drops


def check_quiz(
    gen: GenQuiz, group: SlideGroup, existing_stems: list[str] | None = None
) -> tuple[list[QuestionDraft], DropCounts]:
    drops = DropCounts()
    kept: list[QuestionDraft] = []
    stems: list[str] = list(existing_stems or [])
    for q in gen.questions:
        stem, explanation = q.stem.strip(), q.explanation.strip()
        options = [o.strip() for o in q.options]
        if (
            not stem
            or not explanation
            or len(options) != 4
            or any(not o for o in options)
            or len({o.casefold() for o in options}) != 4
            or not 0 <= q.correct_index <= 3
        ):
            drops.shape += 1
            continue
        cites = valid_citations(q.slides, group)
        if not cites:
            drops.citation += 1
            continue
        if is_duplicate(stem, stems):
            drops.duplicate += 1
            continue
        answer = options[q.correct_index] + " " + explanation
        support = support_for(answer, _cited_texts(cites, group))
        if support == "weak":
            drops.unsupported += 1
            continue
        stems.append(stem)
        kept.append(
            QuestionDraft(
                stem,
                options,
                q.correct_index,
                explanation,
                q.difficulty,
                cites,
                support,
            )
        )
    return kept, drops


def check_summary(gen: GenSummary, group: SlideGroup) -> list[dict]:
    out: list[dict] = []
    for s in gen.sections:
        slides = valid_citations(s.slides, group)
        points = [p.strip() for p in s.points if p.strip()]
        heading = s.heading.strip()
        if not heading or not slides or not points:
            continue
        out.append({"heading": heading, "points": points, "slides": slides})
    return out
