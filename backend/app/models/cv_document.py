"""Model ORM wgranego dokumentu CV (tabela cv_documents)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import utcnow

if TYPE_CHECKING:
    from app.models.candidate import Candidate
    from app.models.offer import JobOffer


class CvDocument(Base):
    """Metadane wgranego pliku CV i status jego przetwarzania w kolejce."""

    __tablename__ = "cv_documents"

    file_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    offer_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("job_offers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(255), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    offer: Mapped[JobOffer] = relationship(back_populates="cv_documents")
    candidate: Mapped[Candidate | None] = relationship(
        back_populates="cv_document",
        uselist=False,
        cascade="all, delete-orphan",
    )