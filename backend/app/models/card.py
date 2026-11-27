from datetime import datetime

from sqlalchemy import JSON, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime, utcnow


class Card(Base):
    __tablename__ = "cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id", ondelete="CASCADE"), index=True)
    lecture_id: Mapped[int | None] = mapped_column(
        ForeignKey("lectures.id", ondelete="SET NULL"), index=True
    )
    source_slides: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    type: Mapped[str] = mapped_column(String(8))  # qa | cloze
    front: Mapped[str] = mapped_column(Text)
    back: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(10))  # draft | approved | rejected
    origin: Mapped[str] = mapped_column(String(4))  # ai | user
    support: Mapped[str] = mapped_column(String(10))  # supported | weak
    easiness: Mapped[float] = mapped_column(Float, default=2.5, server_default="2.5")
    repetitions: Mapped[int] = mapped_column(default=0, server_default="0")
    interval_days: Mapped[int] = mapped_column(default=0, server_default="0")
    due_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, server_default=func.current_timestamp(), onupdate=utcnow
    )
