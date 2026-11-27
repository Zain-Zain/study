from datetime import datetime

from sqlalchemy import Float, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (Index("ix_reviews_user_id_reviewed_at", "user_id", "reviewed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    rating: Mapped[int]
    response_ms: Mapped[int | None]
    reviewed_at: Mapped[datetime] = mapped_column(UTCDateTime)
    easiness_before: Mapped[float] = mapped_column(Float)
    easiness_after: Mapped[float] = mapped_column(Float)
    repetitions_before: Mapped[int]
    repetitions_after: Mapped[int]
    interval_before: Mapped[int]
    interval_after: Mapped[int]
    due_before: Mapped[datetime | None] = mapped_column(UTCDateTime)
    due_after: Mapped[datetime] = mapped_column(UTCDateTime)
