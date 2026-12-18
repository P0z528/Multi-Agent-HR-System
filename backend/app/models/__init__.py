"""Modele SQLAlchemy odwzorowujące schemat bazy PostgreSQL."""

from app.models.candidate import Candidate, CandidateReport, CandidateStatusHistory
from app.models.cv_document import CvDocument
from app.models.offer import JobOffer
from app.models.user import User

__all__ = [
    "Candidate",
    "CandidateReport",
    "CandidateStatusHistory",
    "CvDocument",
    "JobOffer",
    "User",
]