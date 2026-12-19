"""Testy jednostkowe Agenta 3 dopasowującego (`app.agents.matching_agent`)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from langchain_core.runnables import RunnableLambda

from app.agents.graph import AgentHandlers, run_cv_analysis_graph
from app.agents.matching_agent import (
    compute_matching_breakdown,
    normalize_skill,
    run_matching_agent,
)
from app.agents.schemas import (
    CandidateReportPayload,
    ExperienceItem,
    GitHubVerification,
    OfferContext,
    ParsedCV,
)


def _offer(
    *,
    required_skills: list[str] | None = None,
    experience_level: str = "MID",
    salary_min: int | None = 14000,
    salary_max: int | None = 18000,
) -> OfferContext:
    return OfferContext(
        offer_id="offer-match-1",
        title="Backend Python Developer",
        description="Projektowanie API REST w FastAPI oraz praca z PostgreSQL i Dockerem.",
        required_skills=(
            required_skills
            if required_skills is not None
            else ["Python", "FastAPI", "PostgreSQL", "Docker"]
        ),
        experience_level=experience_level,
        salary_min=salary_min,
        salary_max=salary_max,
    )


def _verified_github(
    *,
    confirmed_skills: list[str] | None = None,
    top_languages: list[str] | None = None,
    discrepancies: list[str] | None = None,
) -> GitHubVerification:
    return GitHubVerification(
        status="VERIFIED",
        username="jan-dev",
        public_repos_count=10,
        total_stars=25,
        recent_commits_count=30,
        top_languages=top_languages if top_languages is not None else ["Python"],
        confirmed_skills=(
            confirmed_skills
            if confirmed_skills is not None
            else ["Python", "FastAPI", "PostgreSQL", "Docker"]
        ),
        discrepancies=discrepancies or [],
    )


def test_normalize_skill_unifies_common_aliases():
    assert normalize_skill("Postgres") == normalize_skill("PostgreSQL")
    assert normalize_skill("PostgreSQL 16") == normalize_skill("PostgreSQL")
    assert normalize_skill("Python 3.12,") == normalize_skill("Python")
    assert normalize_skill("k8s") == normalize_skill("Kubernetes")
    assert normalize_skill("React.js") == normalize_skill("React")
    assert normalize_skill("React 18") == normalize_skill("React")
    assert normalize_skill("Node.js") == normalize_skill("Node")
    assert normalize_skill("Docker-Compose") == normalize_skill("docker  compose")
    assert normalize_skill("PY") == normalize_skill("Python 3")
    assert normalize_skill(".NET") == normalize_skill("dotnet")
    assert normalize_skill("C++ 20") == normalize_skill("cpp")


def test_compute_matching_breakdown_perfect_candidate_scores_100():
    cv = ParsedCV(
        full_name="Jan Kowalski",
        skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Redis", "Celery"],
        experience_years=4.0,
        expected_salary=16000,
    )

    breakdown = compute_matching_breakdown(_offer(), cv, _verified_github())

    assert breakdown.matching_score == 100
    assert breakdown.matched_skills == ["Python", "FastAPI", "PostgreSQL", "Docker"]
    assert breakdown.missing_skills == []
    assert breakdown.extra_skills == ["Redis", "Celery"]
    assert breakdown.experience_status == "MEETS_OR_EXCEEDS"
    assert breakdown.salary_status == "WITHIN_RANGE"


def test_compute_matching_breakdown_normalizes_weights_when_salary_missing():
    cv = ParsedCV(
        full_name="Jan Kowalski",
        skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        experience_years=3.0,
        expected_salary=None,
    )

    breakdown = compute_matching_breakdown(_offer(), cv, _verified_github())

    assert breakdown.salary_score is None
    assert breakdown.salary_status == "CANDIDATE_SALARY_NOT_SPECIFIED"
    assert breakdown.matching_score == 100

    no_offer_salary = compute_matching_breakdown(
        _offer(salary_min=None, salary_max=None),
        cv.model_copy(update={"expected_salary": 15000}),
        _verified_github(),
    )
    assert no_offer_salary.salary_score is None
    assert no_offer_salary.salary_status == "OFFER_SALARY_NOT_SPECIFIED"
    assert no_offer_salary.matching_score == 100


def test_compute_matching_breakdown_salary_scoring_cases():
    base_cv = ParsedCV(
        skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        experience_years=3.0,
    )

    in_range = compute_matching_breakdown(
        _offer(),
        base_cv.model_copy(update={"expected_salary": 16000}),
        _verified_github(),
    )
    below_min = compute_matching_breakdown(
        _offer(),
        base_cv.model_copy(update={"expected_salary": 12000}),
        _verified_github(),
    )
    slightly_over = compute_matching_breakdown(
        _offer(),
        base_cv.model_copy(update={"expected_salary": 19800}),  # +10%
        _verified_github(),
    )
    way_over = compute_matching_breakdown(
        _offer(),
        base_cv.model_copy(update={"expected_salary": 26000}),  # +44%
        _verified_github(),
    )

    assert in_range.salary_status == "WITHIN_RANGE"
    assert below_min.salary_status == "BELOW_MIN"
    assert slightly_over.salary_status == "ABOVE_MAX"
    assert way_over.salary_status == "ABOVE_MAX"
    assert way_over.salary_score == 0.0
    assert (
        in_range.matching_score
        >= below_min.matching_score
        > slightly_over.matching_score
        > way_over.matching_score
    )


def test_compute_matching_breakdown_experience_levels_and_overqualification():
    skills = ["Python", "FastAPI", "PostgreSQL", "Docker"]
    gh = _verified_github()

    junior_overqualified = compute_matching_breakdown(
        _offer(experience_level="JUNIOR"),
        ParsedCV(skills=skills, experience_years=7.0),
        gh,
    )
    assert junior_overqualified.experience_status == "OVERQUALIFIED"
    assert junior_overqualified.experience_score == pytest.approx(0.85)

    senior_under = compute_matching_breakdown(
        _offer(experience_level="SENIOR"),
        ParsedCV(skills=skills, experience_years=1.0),
        gh,
    )
    assert senior_under.experience_status == "BELOW_REQUIRED"
    assert senior_under.experience_score == pytest.approx(0.20)

    unknown_with_history = compute_matching_breakdown(
        _offer(experience_level="MID"),
        ParsedCV(
            skills=skills,
            experience_years=None,
            experience=[ExperienceItem(company="Acme", role="Python Dev", duration="2023-2025")],
        ),
        gh,
    )
    assert unknown_with_history.experience_status == "UNKNOWN_YEARS_WITH_HISTORY"
    assert unknown_with_history.experience_score == pytest.approx(0.55)


def test_compute_matching_breakdown_github_status_ordering_and_discrepancies():
    cv = ParsedCV(
        skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        experience_years=3.0,
        expected_salary=16000,
    )

    verified = compute_matching_breakdown(_offer(), cv, _verified_github())
    verified_discrepancy = compute_matching_breakdown(
        _offer(),
        cv,
        _verified_github(discrepancies=["Brak aktywności w deklarowanym Pythonie", "Puste repo"]),
    )
    api_error = compute_matching_breakdown(
        _offer(),
        cv,
        GitHubVerification(status="API_ERROR"),
    )
    not_provided = compute_matching_breakdown(
        _offer(),
        cv,
        GitHubVerification(status="NOT_PROVIDED"),
    )
    not_found = compute_matching_breakdown(
        _offer(),
        cv,
        GitHubVerification(status="NOT_FOUND"),
    )

    assert verified.matching_score > verified_discrepancy.matching_score
    assert verified.matching_score > api_error.matching_score
    assert api_error.matching_score > not_provided.matching_score
    assert not_provided.matching_score > not_found.matching_score


def test_compute_matching_breakdown_uses_skill_aliases_without_false_extras():
    offer = _offer(required_skills=["PostgreSQL", "Kubernetes", "React", "Docker Compose"])
    cv = ParsedCV(
        skills=["Postgres", "k8s", "React.js", "docker-compose", "Redis", "redis"],
        experience_years=3.0,
    )

    breakdown = compute_matching_breakdown(offer, cv, GitHubVerification(status="NOT_PROVIDED"))

    assert breakdown.matched_skills == ["PostgreSQL", "Kubernetes", "React", "Docker Compose"]
    assert breakdown.missing_skills == []
    assert breakdown.extra_skills == ["Redis"]
    assert breakdown.skills_score == pytest.approx(1.0)


def test_compute_matching_breakdown_confirmed_required_never_contradicts_missing():
    offer = _offer(required_skills=["Python", "TypeScript"])
    cv = ParsedCV(skills=["Python"], experience_years=3.0)
    gh = _verified_github(
        confirmed_skills=["Python"],
        top_languages=["Python", "TypeScript"],
    )

    breakdown = compute_matching_breakdown(offer, cv, gh)

    assert breakdown.missing_skills == ["TypeScript"]
    assert breakdown.confirmed_required_skills == ["Python"]
    assert set(breakdown.confirmed_required_skills).isdisjoint(breakdown.missing_skills)


def test_compute_matching_breakdown_is_deterministic():
    cv = ParsedCV(
        skills=["Python", "Docker", "GraphQL"],
        experience_years=2.5,
        expected_salary=17000,
    )
    gh = _verified_github(confirmed_skills=["Python", "Docker"])

    first = compute_matching_breakdown(_offer(), cv, gh)
    second = compute_matching_breakdown(_offer(), cv, gh)

    assert first == second


def test_run_matching_agent_keeps_deterministic_score_even_if_llm_returns_extra_fields():
    cv = ParsedCV(
        skills=["Python", "FastAPI", "Docker", "Redis"],
        experience_years=3.0,
        expected_salary=16000,
    )
    gh = _verified_github(confirmed_skills=["Python", "Docker"])
    expected_breakdown = compute_matching_breakdown(_offer(), cv, gh)

    tampering_llm = RunnableLambda(
        lambda _msgs: {
            "matching_score": 1,  # LLM nie może zmienić wyliczonego wyniku
            "matched_skills": [],
            "experience_fit": "3 lata doświadczenia spełniają wymagania dla poziomu MID.",
            "salary_fit": "Oczekiwane 16000 PLN mieści się w widełkach 14000-18000 PLN.",
            "matching_rationale": "Kandydat dopasowany w 3 z 4 wymaganych technologii.",
        }
    )

    result = run_matching_agent(_offer(), cv, gh, llm_runnable=tampering_llm)

    assert result.matching_score == expected_breakdown.matching_score
    assert result.matched_skills == expected_breakdown.matched_skills
    assert result.missing_skills == expected_breakdown.missing_skills
    assert result.extra_skills == expected_breakdown.extra_skills
    assert "MID" in result.experience_fit
    assert "16000" in result.salary_fit


def test_run_matching_agent_excludes_pii_from_prompt_and_logs(
    caplog: pytest.LogCaptureFixture,
):
    captured_prompt: list[str] = []
    pii_tokens = [
        "Janina Tajna",
        "janina.tajna@example.com",
        "+48 600 999 888",
        "janina-secret-gh",
    ]
    cv = ParsedCV(
        full_name="Janina Tajna",
        email="janina.tajna@example.com",
        phone="+48 600 999 888",
        skills=["Python", "FastAPI"],
        experience_years=3.0,
        github_url="https://github.com/janina-secret-gh",
        github_username="janina-secret-gh",
    )
    gh = GitHubVerification(status="VERIFIED", username="janina-secret-gh", confirmed_skills=["Python"])

    def spy_llm(messages):
        captured_prompt.append("\n".join(str(msg.content) for msg in messages))
        return {
            "experience_fit": "Doświadczenie odpowiada poziomowi MID.",
            "salary_fit": "Brak oczekiwań finansowych w CV.",
            "matching_rationale": "Częściowe dopasowanie kompetencji backendowych.",
        }

    with caplog.at_level(logging.DEBUG, logger="app.agents.matching_agent"):
        run_matching_agent(_offer(), cv, gh, llm_runnable=RunnableLambda(spy_llm))

    combined_prompt = "\n".join(captured_prompt)
    for token in pii_tokens:
        assert token not in combined_prompt
        assert token not in caplog.text


def test_matching_agent_blank_narrative_triggers_graph_json_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    cv_file = tmp_path / "cv_retry_agent3.txt"
    cv_file.write_text("CV tekst", encoding="utf-8")
    attempts = 0

    def flaky_narrative(_msgs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return {
                "experience_fit": "   ",
                "salary_fit": "OK",
                "matching_rationale": "OK",
            }
        return {
            "experience_fit": "3 lata doświadczenia spełniają wymagania MID.",
            "salary_fit": "Oczekiwania w widełkach oferty.",
            "matching_rationale": "Bardzo dobre dopasowanie do oferty.",
        }

    monkeypatch.setattr(
        "app.agents.matching_agent.get_structured_model",
        lambda *_args, **_kwargs: RunnableLambda(flaky_narrative),
    )

    handlers = AgentHandlers(
        parse_cv=lambda _: ParsedCV(
            full_name="Kandydat",
            skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
            experience_years=3.0,
            expected_salary=16000,
        ),
        build_report=lambda _o, _p, _g, _m: CandidateReportPayload(
            review_summary="Raport końcowy.",
            strengths=["Python"],
            weaknesses=[],
            recommendation="INVITE",
        ),
    )

    output = run_cv_analysis_graph(cv_file, _offer(), handlers=handlers, max_json_retries=2)

    assert attempts == 2
    assert output.matching_result.matching_score == 90
    assert any("matching" in warning for warning in output.warnings)
