import json

from sqlalchemy import select

from app.models import Slide
from tests.anthropic_fake import variant
from tests.reading_seed import seed_ready_lecture


def text_for(n: int) -> str:
    return f"Concept{n} explains topic{n} with gradient descent update rule alpha"


def seed_generation_lecture(factory, settings, slides: int = 3, *, empty: bool = False) -> int:
    """A ready lecture with `slides` plain slides, each with its own searchable text."""
    lecture_id = seed_ready_lecture(factory, settings, flagged=0, plain=slides)
    with factory() as db:
        for slide in db.scalars(select(Slide).where(Slide.lecture_id == lecture_id)):
            slide.text = "" if empty else text_for(slide.number)
        db.commit()
    return lecture_id


def card(n: int, kind: str = "qa", **over) -> dict:
    body = {
        "kind": kind,
        "front": f"What does concept{n} explain about topic{n}?",
        "back": f"topic{n} with gradient descent",
        "slides": [n],
    }
    if kind == "cloze":
        body["front"] = f"Concept{n} explains {{{{c1::topic{n}}}}} with the update rule alpha"
        body["back"] = ""
    body.update(over)
    return body


def cards_response(*cards: dict) -> dict:
    return variant(text=json.dumps({"cards": list(cards)}))


def question(n: int, **over) -> dict:
    body = {
        "stem": f"Which topic does concept{n} explain?",
        "options": [f"topic{n}", "bananas", "weather", "football"],
        "correct_index": 0,
        "explanation": f"Concept{n} explains topic{n} with gradient descent.",
        "difficulty": "easy",
        "slides": [n],
    }
    body.update(over)
    return body


def quiz_response(*questions: dict) -> dict:
    return variant(text=json.dumps({"questions": list(questions)}))


def summary_response(*sections: dict) -> dict:
    return variant(text=json.dumps({"sections": list(sections)}))


def section(heading: str, n: int) -> dict:
    return {"heading": heading, "points": [f"topic{n} with gradient descent"], "slides": [n]}
