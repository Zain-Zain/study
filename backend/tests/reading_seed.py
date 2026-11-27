import struct
import zlib

from sqlalchemy import select

from app.models import Lecture, Slide, Subject, User
from app.services.storage import (
    lecture_dir,
    new_storage_key,
    slide_image_path,
    slides_dir,
)
from app.services.users import ensure_local_user


def png_bytes(width: int = 1280, height: int = 720) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\x00\x00"))
        + chunk(b"IEND", b"")
    )


def seed_ready_lecture(
    factory,
    settings,
    *,
    flagged: int = 3,
    plain: int = 1,
    status: str = "ready",
    other_user: bool = False,
    text: str = "Gradient",
    size: tuple[int, int] = (1280, 720),
) -> int:
    """A lecture with `flagged` image-heavy slides (1..flagged) then `plain` text slides."""
    with factory() as db:
        if other_user:
            user = User(email="other@example.com", monthly_budget_usd=1.0)
            db.add(user)
            db.flush()
        else:
            user = ensure_local_user(db, settings.user_monthly_budget_usd)
        subject = Subject(user_id=user.id, name="ML", name_key=f"ml{user.id}")
        db.add(subject)
        db.flush()
        key = new_storage_key()
        directory = lecture_dir(settings.uploads_dir, user.id, key)
        slides_dir(directory).mkdir(parents=True)
        total = flagged + plain
        lecture = Lecture(
            user_id=user.id,
            subject_id=subject.id,
            title="Lecture",
            original_filename="lecture.pdf",
            sha256=key + key,
            storage_key=key,
            size_bytes=1,
            page_count=total,
            status=status,
        )
        db.add(lecture)
        db.flush()
        for number in range(1, total + 1):
            is_flagged = number <= flagged
            db.add(
                Slide(
                    user_id=user.id,
                    lecture_id=lecture.id,
                    number=number,
                    text=text if is_flagged else "Plenty of text " * 20,
                    blocks=[],
                    char_count=len(text),
                    image_coverage=0.9 if is_flagged else 0.1,
                    needs_vision=is_flagged,
                    has_image=True,
                )
            )
            slide_image_path(directory, number, "full").write_bytes(png_bytes(*size))
        db.commit()
        return lecture.id


def slide_rows(factory, lecture_id) -> list[Slide]:
    with factory() as db:
        return list(
            db.scalars(
                select(Slide).where(Slide.lecture_id == lecture_id).order_by(Slide.number)
            )
        )
