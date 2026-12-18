"""Model ORM oferty pracy (tabela job_offers)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import JSON_TYPE, new_id, utcnow

if TYPE_CHECKING:
    from app.models.candidate import Candidate
    from app.models.cv_document import CvDocument


class JobOffer(Base):
    """Oferta pracy wraz z wymaganiami do dopasowania kandydatów."""

    __tablename__ = "job_offers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    required_skills: Mapped[list[str]] = mapped_column(JSON_TYPE, default=list, nullable=False)
    experience_level: Mapped[str] = mapped_column(String(32), default="MID", nullable=False)
    salary_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    cv_documents: Mapped[list[CvDocument]] = relationship(
        back_populates="offer",
        cascade="all, delete-orphan",
    )
    candidates: Mapped[list[Candidate]] = relationship(
        back_populates="offer",
        cascade="all, delete-orphan",
    )