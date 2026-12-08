"""Testy walidacji wspólnych schematów Pydantic dla agentów AI."""

import pytest
from pydantic import ValidationError

from app.agents import (
    AnalysisGraphOutput,
    CandidateReportPayload,
    EducationItem,
    ExperienceItem,
    GitHubVerification,
    MatchingResult,
    OfferContext,
    ParsedCV,
)


def test_offer_context_accepts_valid_salary_range():
    offer = OfferContext(
        offer_id="oferta-1",
        title="Mid Python Developer",
        required_skills=["Python", "FastAPI"],
        salary_min=12000,
        salary_max=16000,
    )
    assert offer.experience_level == "MID"
    assert offer.salary_max == 16000


def test_offer_context_rejects_inverted_salary_range():
    with pytest.raises(ValidationError):
        OfferContext(
            offer_id="oferta-1",
            title="Mid Python Developer",
            salary_min=18000,
            salary_max=12000,
        )


def test_matching_result_validates_score_bounds():
    assert MatchingResult(matching_score=0).matching_score == 0
    assert MatchingResult(matching_score=100).matching_score == 100

    with pytest.raises(ValidationError):
        MatchingResult(matching_score=-1)
    with pytest.raises(ValidationError):
        MatchingResult(matching_score=101)


def test_github_verification_and_report_reject_invalid_literals():
    with pytest.raises(ValidationError):
        GitHubVerification(status="UNKNOWN")
    with pytest.raises(ValidationError):
        GitHubVerification(public_repos_count=-5)
    with pytest.raises(ValidationError):
        CandidateReportPayload(review_summary="Ok", recommendation="MAYBE")


def test_parsed_cv_defaults_and_non_negative_fields():
    empty = ParsedCV()
    assert empty.full_name == "Nieznany kandydat"
    assert empty.skills == []

    with pytest.raises(ValidationError):
        ParsedCV(experience_years=-0.5)
    with pytest.raises(ValidationError):
        ParsedCV(expected_salary=-100)


def test_analysis_graph_output_roundtrip_json():
    output = AnalysisGraphOutput(
        parsed_cv=ParsedCV(
            full_name="Jan Kowalski",
            email="jan@example.com",
            skills=["Python", "FastAPI", "Docker"],
            experience_years=3.5,
            education=[EducationItem(school="Politechnika", degree="Inż.", years="2020-2024")],
            experience=[
                ExperienceItem(
                    company="Tech Sp. z o.o.",
                    role="Backend Developer",
                    duration="2022-2026",
                    highlights=["Budowa REST API w FastAPI"],
                )
            ],
            github_url="https://github.com/jankowalski",
            github_username="jankowalski",
        ),
        github_verification=GitHubVerification(
            status="VERIFIED",
            username="jankowalski",
            public_repos_count=12,
            total_stars=34,
            recent_commits_count=48,
            top_languages=["Python"],
            confirmed_skills=["Python"],
        ),
        matching_result=MatchingResult(
            matching_score=85,
            matched_skills=["Python", "FastAPI"],
            missing_skills=["Kubernetes"],
            extra_skills=["Docker"],
            experience_fit="Zgodne z poziomem MID",
            salary_fit="W ramach widełek",
            matching_rationale="Mocne doświadczenie w Pythonie i FastAPI.",
        ),
        report_summary=CandidateReportPayload(
            review_summary="Solidny kandydat backendowy z aktywnym profilem GitHub.",
            strengths=["Potwierdzona znajomość Pythona", "Doświadczenie w FastAPI"],
            weaknesses=["Brak doświadczenia z Kubernetes"],
            recommendation="INVITE",
        ),
        model_name="qwen2.5:7b",
    )

    dumped = output.model_dump_json()
    restored = AnalysisGraphOutput.model_validate_json(dumped)
    assert restored == output
    assert restored.matching_result.matching_score == 85
    assert restored.github_verification.status == "VERIFIED"
