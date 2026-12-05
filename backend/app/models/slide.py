from sqlalchemy import JSON, Float, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Slide(Base):
    __tablename__ = "slides"
    __table_args__ = (UniqueConstraint("lecture_id", "number", name="uq_slides_lecture_id_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    lecture_id: Mapped[int] = mapped_column(
        ForeignKey("lectures.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    blocks: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    char_count: Mapped[int]
    image_coverage: Mapped[float] = mapped_column(Float)
    needs_vision: Mapped[bool] = mapped_column(default=False, server_default="0")
    has_image: Mapped[bool] = mapped_column(default=False, server_default="0")
    vision_text: Mapped[str | None] = mapped_column(Text)  # from the vision pass
    vision_description: Mapped[str | None] = mapped_column(Text)
    vision_error: Mapped[str | None] = mapped_column(Text)
