from typing import Literal

from pydantic import BaseModel

from app.generation.groups import SlideGroup

CARDS_PROMPT_VERSION = "cards-v1"
QUIZ_PROMPT_VERSION = "quiz-v1"
SUMMARY_PROMPT_VERSION = "summary-v1"

GROUNDING_SYSTEM = """You write study material from lecture slides.

Rules:
- Use only the slides provided. Do not add facts from outside them.
- Cite slide numbers using the n attribute of the <slide n="..."> tags.
- Never cite a slide you did not actually use for that item.
- Skip slides with no study content, such as titles, agendas and thank-you slides.
- Keep code, formulas and numbers exact, as written on the slides.
- Accuracy over quantity: write fewer items rather than unsupported ones."""


class GenCard(BaseModel):
    kind: Literal["qa", "cloze"]
    front: str
    back: str
    slides: list[int]


class GenCards(BaseModel):
    cards: list[GenCard]


class GenQuestion(BaseModel):
    stem: str
    options: list[str]
    correct_index: int
    explanation: str
    difficulty: Literal["easy", "medium", "hard"]
    slides: list[int]


class GenQuiz(BaseModel):
    questions: list[GenQuestion]


class GenSection(BaseModel):
    heading: str
    points: list[str]
    slides: list[int]


class GenSummary(BaseModel):
    sections: list[GenSection]


def system_blocks(group: SlideGroup) -> list[dict]:
    slides = "\n".join(f'<slide n="{n}">\n{text}\n</slide>' for n, text in group.slides)
    return [
        {"type": "text", "text": GROUNDING_SYSTEM},
        {"type": "text", "text": slides, "cache_control": {"type": "ephemeral"}},
    ]


_KIND_TEXT = {
    "qa": 'Write only question-and-answer cards (kind "qa").',
    "cloze": 'Write only cloze cards (kind "cloze").',
    "mixed": 'Mix question-and-answer cards (kind "qa") and cloze cards (kind "cloze").',
}


def cards_messages(target: int, kinds: str) -> list[dict]:
    text = (
        f"Write about {target} flashcards from these slides. Kinds: {kinds}. "
        f"{_KIND_TEXT.get(kinds, _KIND_TEXT['mixed'])}\n"
        "- qa: front is a clear question, back is a short answer.\n"
        "- cloze: put the whole sentence in front with 1 or 2 hidden parts written as "
        "{{c1::hidden}}. Hide key terms only, 1 to 6 words each, and leave back empty. "
        "Keep at least 3 visible words.\n"
        "Each card cites the slides it came from in slides. "
        "Accuracy over quantity: fewer cards rather than unsupported ones."
    )
    return [{"role": "user", "content": text}]


def quiz_messages(target: int) -> list[dict]:
    text = (
        f"Write about {target} multiple-choice questions from these slides. "
        "Each question has exactly 4 options, all different, with one correct answer. "
        "Give correct_index as 0 to 3, a short explanation of why it is right, "
        "a difficulty of easy, medium or hard, and the slides it came from in slides. "
        "Accuracy over quantity: fewer questions rather than unsupported ones."
    )
    return [{"role": "user", "content": text}]


def summary_messages() -> list[dict]:
    text = (
        "Summarise these slides as a few sections. Each section has a short heading, "
        "a list of concise points, and the slides it came from in slides. "
        "Cover only what the slides say."
    )
    return [{"role": "user", "content": text}]
