"""Modele ORM kandydata, raportu analizy oraz historii statusów."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import JSON_TYPE, new_id, utcnow

if TYPE_CHECKING:
    from app.models.cv_document import CvDocument
    from app.models.offer import JobOffer


class Candidate(Base):
    """Kandydat wyekstrahowany z CV i przypisany do oferty pracy."""

    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    offer_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("job_offers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    file_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("cv_documents.file_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    github_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    github_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    matching_score: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    recruitment_status: Mapped[str] = mapped_column(
        String(32),
        default="NEW",
        index=True,
        nullable=False,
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

    offer: Mapped[JobOffer] = relationship(back_populates="candidates")
    cv_document: Mapped[CvDocument] = relationship(back_populates="candidate")
    report: Mapped[CandidateReport | None] = relationship(
        back_populates="candidate",
        uselist=False,
        cascade="all, delete-orphan",
    )
    status_history: Mapped[list[CandidateStatusHistory]] = relationship(
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="CandidateStatusHistory.changed_at",
    )


class CandidateReport(Base):
    """Ustrukturyzowany raport z czterech agentów zapisywany jako JSONB."""

    __tablename__ = "candidate_reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("candidates.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    parsed_cv: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    github_verification: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    matching_result: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    report_summary: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )

    candidate: Mapped[Candidate] = relationship(back_populates="report")


class CandidateStatusHistory(Base):
    """Historia zmian statusu rekrutacyjnego kandydata."""

    __tablename__ = "candidate_status_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("candidates.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    old_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_by_id: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )

    candidate: Mapped[Candidate] = relationship(back_populates="status_history")