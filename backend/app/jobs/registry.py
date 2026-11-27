from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Job
from app.services.generation import generate_material
from app.services.lecture_processing import process_lecture
from app.services.slide_reading import read_slides

HANDLERS: dict[str, Callable[[Session, Settings, Job, Callable[[], bool]], None]] = {
    "extract_lecture": process_lecture,
    "read_slides": read_slides,
    "generate_cards": generate_material,
    "generate_quiz": generate_material,
    "generate_summary": generate_material,
}
