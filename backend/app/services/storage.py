import re
import shutil
from pathlib import Path
from typing import Literal
from uuid import uuid4

_KEY = re.compile(r"^[0-9a-f]{32}$")


def new_storage_key() -> str:
    return uuid4().hex


def lecture_dir(uploads_dir: Path, user_id: int, storage_key: str) -> Path:
    if not _KEY.fullmatch(storage_key):
        raise ValueError("invalid storage key")
    return uploads_dir / str(user_id) / storage_key


def source_path(lecture_directory: Path) -> Path:
    return lecture_directory / "source.pdf"


def slides_dir(lecture_directory: Path) -> Path:
    return lecture_directory / "slides"


def slide_image_path(
    lecture_directory: Path, number: int, size: Literal["full", "thumb"]
) -> Path:
    suffix = "-thumb" if size == "thumb" else ""
    return slides_dir(lecture_directory) / f"{number:03d}{suffix}.png"


def remove_lecture_dir(lecture_directory: Path) -> None:
    shutil.rmtree(lecture_directory, ignore_errors=True)
