from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    predictions: Mapped[list["Prediction"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="Prediction.created_at.desc()"
    )


class Prediction(Base):
    """One run of the analyzer: the inputs the student gave + everything we computed."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    # inputs
    cgpa: Mapped[float] = mapped_column(Float)
    projects: Mapped[int] = mapped_column(Integer)
    internships: Mapped[int] = mapped_column(Integer)
    backlogs: Mapped[int] = mapped_column(Integer)
    skills: Mapped[list] = mapped_column(JSON)
    goal: Mapped[str] = mapped_column(String(50))
    primary_domain: Mapped[str] = mapped_column(String(100))
    secondary_domain: Mapped[str] = mapped_column(String(100), default="")

    # outputs
    score: Mapped[int] = mapped_column(Integer)
    breakdown: Mapped[dict] = mapped_column(JSON)
    eligible: Mapped[list] = mapped_column(JSON)
    stretch: Mapped[list] = mapped_column(JSON)
    skills_gap: Mapped[list] = mapped_column(JSON)
    action_plan: Mapped[str] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="predictions")
