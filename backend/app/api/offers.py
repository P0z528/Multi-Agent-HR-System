"""CRUD ofert pracy przechowywanych w PostgreSQL."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_current_user
from app.db.session import get_db
from app.models.candidate import Candidate
from app.models.offer import JobOffer

router = APIRouter(
    prefix="/offers",
    tags=["offers"],
    dependencies=[Depends(require_current_user)],
)

OfferStatus = Literal["OPEN", "CLOSED", "DRAFT"]
ExperienceLevel = Literal["JUNIOR", "MID", "SENIOR", "LEAD"]


class OfferPayload(BaseModel):
    """Pola oferty przy tworzeniu i pełnej edycji."""

    title: str = Field(min_length=1, max_length=255)
    description: str = ""
    required_skills: list[str] = Field(default_factory=list)
    experience_level: ExperienceLevel = "MID"
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    status: OfferStatus = "OPEN"

    @model_validator(mode="after")
    def salary_range_is_ordered(self) -> OfferPayload:
        """Dolna granica widełek nie może przekraczać górnej."""
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("salary_min nie może być większe niż salary_max.")
        return self


class OfferOut(BaseModel):
    """Oferta zwracana przez API razem z liczbą kandydatów."""

    id: str
    title: str
    description: str
    required_skills: list[str]
    experience_level: str
    salary_min: int | None
    salary_max: int | None
    status: str
    candidates_count: int
    created_at: datetime
    updated_at: datetime


class OfferListResponse(BaseModel):
    """Lista ofert, opcjonalnie zawężona statusem."""

    items: list[OfferOut]


@router.get("", summary="Lista ofert")
def list_offers(
    status: OfferStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> OfferListResponse:
    """Zwraca oferty od najnowszej. Parametr status zawęża wynik."""
    query = select(JobOffer).order_by(JobOffer.created_at.desc())
    if status is not None:
        query = query.where(JobOffer.status == status)
    offers = db.scalars(query).all()
    return OfferListResponse(items=[_offer_out(db, offer) for offer in offers])


@router.post("", status_code=201, summary="Utworzenie oferty")
def create_offer(
    payload: OfferPayload,
    db: Session = Depends(get_db),
    current: dict[str, str] = Depends(require_current_user),
) -> OfferOut:
    """Zapisuje nową ofertę i przypisuje ją do zalogowanego rekrutera."""
    offer = JobOffer(
        title=payload.title.strip(),
        description=payload.description,
        required_skills=payload.required_skills,
        experience_level=payload.experience_level,
        salary_min=payload.salary_min,
        salary_max=payload.salary_max,
        status=payload.status,
        created_by_id=current["id"],
    )
    db.add(offer)
    db.commit()
    db.refresh(offer)
    return _offer_out(db, offer)


@router.get("/{offer_id}", summary="Szczegóły oferty")
def get_offer(offer_id: str, db: Session = Depends(get_db)) -> OfferOut:
    """Zwraca jedną ofertę albo 404."""
    return _offer_out(db, _existing_offer(db, offer_id))


@router.put("/{offer_id}", summary="Edycja oferty")
def update_offer(offer_id: str, payload: OfferPayload, db: Session = Depends(get_db)) -> OfferOut:
    """Nadpisuje pola istniejącej oferty."""
    offer = _existing_offer(db, offer_id)
    offer.title = payload.title.strip()
    offer.description = payload.description
    offer.required_skills = payload.required_skills
    offer.experience_level = payload.experience_level
    offer.salary_min = payload.salary_min
    offer.salary_max = payload.salary_max
    offer.status = payload.status
    db.commit()
    db.refresh(offer)
    return _offer_out(db, offer)


@router.delete("/{offer_id}", status_code=204, summary="Usunięcie oferty")
def delete_offer(offer_id: str, db: Session = Depends(get_db)) -> Response:
    """Usuwa ofertę razem z powiązanymi CV i kandydatami."""
    offer = _existing_offer(db, offer_id)
    db.delete(offer)
    db.commit()
    return Response(status_code=204)


def _existing_offer(db: Session, offer_id: str) -> JobOffer:
    offer = db.get(JobOffer, offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Nie ma takiej oferty.")
    return offer


def _offer_out(db: Session, offer: JobOffer) -> OfferOut:
    count = db.scalar(
        select(func.count()).select_from(Candidate).where(Candidate.offer_id == offer.id)
    )
    return OfferOut(
        id=offer.id,
        title=offer.title,
        description=offer.description,
        required_skills=list(offer.required_skills or []),
        experience_level=offer.experience_level,
        salary_min=offer.salary_min,
        salary_max=offer.salary_max,
        status=offer.status,
        candidates_count=int(count or 0),
        created_at=offer.created_at,
        updated_at=offer.updated_at,
    )
