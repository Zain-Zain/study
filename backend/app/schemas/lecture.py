from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

LectureTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Progress(BaseModel):
    done: int
    total: int


class WarningOut(BaseModel):
    slide: int | None = None
    code: str
    message: str


class BlockOut(BaseModel):
    type: str
    text: str
    level: int | None = None
    rows: list[list[str]] | None = None


class LectureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    title: str
    original_filename: str
    page_count: int
    size_bytes: int
    status: str
    error: str | None
    needs_vision_count: int
    progress: Progress | None
    created_at: datetime
    updated_at: datetime


class LectureUploadOut(LectureOut):
    reused: bool


class LectureDetailOut(LectureOut):
    warnings: list[WarningOut]


class SlideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    text: str
    blocks: list[BlockOut]
    char_count: int
    image_coverage: float
    needs_vision: bool
    has_image: bool
    vision_text: str | None


class LectureUpdate(BaseModel):
    title: LectureTitle
