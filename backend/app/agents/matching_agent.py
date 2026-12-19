"""Agent 3 (dopasowujący): deterministyczny scoring + uzasadnienie LLM (WF-05).

Architektura hybrydowa:
1. Warstwa deterministyczna w Pythonie (`compute_matching_breakdown`) wylicza na
   podstawie jawnych wag powtarzalny wskaźnik `matching_score` (0-100) oraz podział
   kompetencji na `matched_skills`, `missing_skills` i `extra_skills`.
2. Model LLM (Ollama przez `get_structured_model`) otrzymuje wyłącznie zanonimizowane
   fakty i gotowy wynik liczbowy, generując opisowe pola tekstowe (`experience_fit`,
   `salary_fit`, `matching_rationale`) bez możliwości zmiany wyliczonego wyniku.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field, field_validator

from app.agents.llm import get_structured_model
from app.agents.schemas import (
    GitHubVerification,
    MatchingResult,
    OfferContext,
    ParsedCV,
)

logger = logging.getLogger(__name__)

# Jawne wagi kryteriów oceny (suma = 1.00; przy braku danych o wynagrodzeniu
# pozostałe 0.90 jest normalizowane proporcjonalnie do 100%).
WEIGHT_SKILLS = 0.55
WEIGHT_GITHUB = 0.15
WEIGHT_EXPERIENCE = 0.20
WEIGHT_SALARY = 0.10

_GITHUB_STATUS_BASELINES: dict[str, float] = {
    "API_ERROR": 0.50,
    "NOT_PROVIDED": 0.35,
    "NOT_FOUND": 0.15,
}

# Mapowanie poziomu stanowiska na (minimalna liczba lat, próg nadkwalifikacji lub None).
_EXPERIENCE_LEVEL_BOUNDS: dict[str, tuple[float, float | None]] = {
    "INTERN": (0.0, 3.0),
    "STAZ": (0.0, 3.0),
    "STAŻ": (0.0, 3.0),
    "JUNIOR": (0.0, 5.0),
    "MID": (2.0, None),
    "REGULAR": (2.0, None),
    "SENIOR": (5.0, None),
    "LEAD": (7.0, None),
    "PRINCIPAL": (7.0, None),
    "STAFF": (7.0, None),
    "ARCHITECT": (7.0, None),
}

_SKILL_ALIASES: dict[str, str] = {
    "py": "python",
    "python3": "python",
    "python 3": "python",
    "js": "javascript",
    "ecmascript": "javascript",
    "es6": "javascript",
    "ts": "typescript",
    "postgres": "postgresql",
    "psql": "postgresql",
    "postgresql": "postgresql",
    "mariadb": "mysql",
    "mongo": "mongodb",
    "reactjs": "react",
    "react.js": "react",
    "react js": "react",
    "nextjs": "nextjs",
    "next.js": "nextjs",
    "next js": "nextjs",
    "vuejs": "vue",
    "vue.js": "vue",
    "vue js": "vue",
    "nodejs": "nodejs",
    "node.js": "nodejs",
    "node js": "nodejs",
    "node": "nodejs",
    "k8s": "kubernetes",
    "docker-compose": "docker compose",
    "docker compose": "docker compose",
    "tailwind": "tailwindcss",
    "tailwind css": "tailwindcss",
    "rest": "rest api",
    "restful": "rest api",
    "restful api": "rest api",
    "fast api": "fastapi",
    "sql alchemy": "sqlalchemy",
    "csharp": "c#",
    "cpp": "c++",
    "dotnet": ".net",
    ".net core": ".net",
    "golang": "go",
    "sklearn": "scikit-learn",
    "gh actions": "github actions",
    "cicd": "ci/cd",
    "ci cd": "ci/cd",
    "html5": "html",
    "css3": "css",
    "amazon web services": "aws",
    "google cloud": "gcp",
    "google cloud platform": "gcp",
    "lang chain": "langchain",
    "lang graph": "langgraph",
    "pydantic v2": "pydantic",
}

_WHITESPACE_RE = re.compile(r"\s+")
_TRAILING_VERSION_RE = re.compile(r"\s+v?\d+(?:\.\d+)*$")

_SYSTEM_PROMPT = """\
Jesteś Agentem 3 (dopasowującym) w systemie wspomagania rekrutacji IT.
Twoim zadaniem jest wyłącznie przygotowanie krótkiego, rzeczowego uzasadnienia po polsku
dla wyniku dopasowania obliczonego wcześniej deterministycznie przez silnik scoringowy.

Zasady bezwzględne:
1. NIE zmieniaj ani NIE podważaj wyliczonego wyniku `matching_score` ani list umiejętności.
2. NIE wymyślaj żadnych technologii, lat doświadczenia ani kwot, których nie ma w danych wejściowych.
3. Wyraźnie rozróżniaj umiejętności zadeklarowane w CV od potwierdzonych na GitHubie.
4. Pole `experience_fit` (1-2 zdania): oceń dopasowanie doświadczenia kandydata do poziomu oferty.
5. Pole `salary_fit` (1-2 zdania): oceń dopasowanie oczekiwań finansowych do widełek oferty;
   jeśli brak oczekiwań w CV lub widełek w ofercie, napisz to wprost bez zgadywania.
6. Pole `matching_rationale` (2-4 zdania): podsumuj dlaczego wynik wynosi dokładnie tyle procent,
   wskazując najważniejsze dopasowania, braki oraz wpływ weryfikacji GitHub.
"""


class _MatchingNarrative(BaseModel):
    """Wyłącznie opisowa część wyniku Agenta 3 generowana przez lokalny model LLM."""

    experience_fit: str = Field(
        min_length=1,
        description="Krótka ocena zgodności poziomu doświadczenia z ofertą (1-2 zdania po polsku).",
    )
    salary_fit: str = Field(
        min_length=1,
        description="Krótka ocena dopasowania wynagrodzenia do widełek oferty (1-2 zdania).",
    )
    matching_rationale: str = Field(
        min_length=1,
        description="Zwięzłe uzasadnienie wyliczonego wskaźnika matching_score (2-4 zdania).",
    )

    @field_validator("experience_fit", "salary_fit", "matching_rationale")
    @classmethod
    def _must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Pole opisowe nie może być puste.")
        return cleaned


@dataclass(frozen=True)
class MatchingBreakdown:
    """Jawny, deterministyczny rozkład składowych wyniku dopasowania kandydata."""

    matching_score: int
    matched_skills: list[str]
    missing_skills: list[str]
    extra_skills: list[str]
    confirmed_required_skills: list[str]
    skills_score: float
    github_score: float
    experience_score: float
    salary_score: float | None
    experience_status: str
    salary_status: str


def normalize_skill(skill: str) -> str:
    """Normalizuje nazwę technologii do postaci kanonicznej na potrzeby porównań."""
    cleaned = _WHITESPACE_RE.sub(" ", skill.strip(" ,;:").lower())
    if cleaned in _SKILL_ALIASES:
        return _SKILL_ALIASES[cleaned]
    without_version = _TRAILING_VERSION_RE.sub("", cleaned).strip()
    if without_version:
        return _SKILL_ALIASES.get(without_version, without_version)
    return cleaned


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _deduplicated_skill_map(skills: list[str]) -> dict[str, str]:
    """Buduje mapę `{kanoniczna_nazwa: etykieta_do_wyświetlenia}` bez duplikatów."""
    result: dict[str, str] = {}
    for raw in skills:
        label = _WHITESPACE_RE.sub(" ", raw.strip())
        if not label:
            continue
        key = normalize_skill(label)
        if key and key not in result:
            result[key] = label
    return result


def _score_github(
    required_map: dict[str, str],
    candidate_map: dict[str, str],
    github_verification: GitHubVerification,
) -> tuple[float, list[str]]:
    """Wylicza składową weryfikacji GitHub (0.0-1.0) oraz potwierdzone wymagane skille."""
    if github_verification.status != "VERIFIED":
        baseline = _GITHUB_STATUS_BASELINES.get(github_verification.status, 0.35)
        return baseline, []

    github_evidence = {
        normalize_skill(item)
        for item in (*github_verification.confirmed_skills, *github_verification.top_languages)
        if item.strip()
    }
    confirmed_required = [
        label
        for key, label in required_map.items()
        if key in candidate_map and key in github_evidence
    ]

    activity = 0.0
    if github_verification.public_repos_count > 0:
        activity += 0.15
    if github_verification.recent_commits_count > 0 or github_verification.total_stars > 0:
        activity += 0.15

    if required_map:
        confirmation = 0.70 * (len(confirmed_required) / len(required_map))
    elif candidate_map:
        confirmed_cv = sum(1 for key in candidate_map if key in github_evidence)
        confirmation = 0.70 * (confirmed_cv / len(candidate_map))
    else:
        confirmation = 0.0

    discrepancy_penalty = 0.15 * len(github_verification.discrepancies)
    return _clamp(activity + confirmation - discrepancy_penalty), confirmed_required


def _score_experience(offer: OfferContext, parsed_cv: ParsedCV) -> tuple[float, str]:
    """Wylicza składową doświadczenia (0.0-1.0) i zwraca etykietę dopasowania."""
    level_key = offer.experience_level.strip().upper()
    min_years, overqualified_above = _EXPERIENCE_LEVEL_BOUNDS.get(level_key, (2.0, None))
    years = parsed_cv.experience_years

    if years is None:
        if parsed_cv.experience:
            return 0.55, "UNKNOWN_YEARS_WITH_HISTORY"
        if min_years == 0.0:
            return 0.75, "ENTRY_LEVEL_NO_YEARS"
        return 0.30, "UNKNOWN_EXPERIENCE"

    if years >= min_years:
        if overqualified_above is not None and years > overqualified_above:
            return 0.85, "OVERQUALIFIED"
        return 1.0, "MEETS_OR_EXCEEDS"

    ratio = max(0.10, years / min_years)
    return _clamp(ratio), "BELOW_REQUIRED"


def _score_salary(offer: OfferContext, parsed_cv: ParsedCV) -> tuple[float | None, str]:
    """Wylicza składową wynagrodzenia (0.0-1.0) lub `None`, gdy brak danych do porównania."""
    expected = parsed_cv.expected_salary
    if offer.salary_min is None and offer.salary_max is None:
        return None, "OFFER_SALARY_NOT_SPECIFIED"
    if expected is None:
        return None, "CANDIDATE_SALARY_NOT_SPECIFIED"

    below_min = offer.salary_min is not None and expected < offer.salary_min
    above_max = offer.salary_max is not None and expected > offer.salary_max

    if not below_min and not above_max:
        return 1.0, "WITHIN_RANGE"
    if below_min:
        return 0.90, "BELOW_MIN"

    salary_max = offer.salary_max
    if salary_max is None:
        return 1.0, "WITHIN_RANGE"

    over_ratio = (expected - salary_max) / max(1, salary_max)
    return _clamp(1.0 - 2.5 * over_ratio), "ABOVE_MAX"


def compute_matching_breakdown(
    offer: OfferContext,
    parsed_cv: ParsedCV,
    github_verification: GitHubVerification,
) -> MatchingBreakdown:
    """Oblicza w pełni deterministyczny wynik dopasowania i podział kompetencji.

    Wagi składowych:
    - `55%` - pokrycie wymaganych umiejętności (`offer.required_skills`),
    - `15%` - potwierdzenie kompetencji i aktywność na GitHubie,
    - `20%` - dopasowanie poziomu doświadczenia (`offer.experience_level`),
    - `10%` - dopasowanie oczekiwanego wynagrodzenia do widełek oferty (gdy oba
      zestawy danych są dostępne; w przeciwnym razie wagi pozostałych 90% są
      normalizowane proporcjonalnie do 100%).
    """
    required_map = _deduplicated_skill_map(offer.required_skills)

    candidate_sources = list(parsed_cv.skills)
    if github_verification.status == "VERIFIED":
        candidate_sources.extend(github_verification.confirmed_skills)
    candidate_map = _deduplicated_skill_map(candidate_sources)

    matched_skills = [label for key, label in required_map.items() if key in candidate_map]
    missing_skills = [label for key, label in required_map.items() if key not in candidate_map]
    extra_skills = [label for key, label in candidate_map.items() if key not in required_map]

    if required_map:
        skills_score = len(matched_skills) / len(required_map)
    else:
        skills_score = 0.60 if candidate_map else 0.30

    github_score, confirmed_required = _score_github(
        required_map,
        candidate_map,
        github_verification,
    )
    experience_score, experience_status = _score_experience(offer, parsed_cv)
    salary_score, salary_status = _score_salary(offer, parsed_cv)

    weighted_sum = (
        WEIGHT_SKILLS * skills_score
        + WEIGHT_GITHUB * github_score
        + WEIGHT_EXPERIENCE * experience_score
    )
    active_weight = WEIGHT_SKILLS + WEIGHT_GITHUB + WEIGHT_EXPERIENCE
    if salary_score is not None:
        weighted_sum += WEIGHT_SALARY * salary_score
        active_weight += WEIGHT_SALARY

    matching_score = max(0, min(100, round((weighted_sum / active_weight) * 100)))

    return MatchingBreakdown(
        matching_score=matching_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        extra_skills=extra_skills,
        confirmed_required_skills=confirmed_required,
        skills_score=skills_score,
        github_score=github_score,
        experience_score=experience_score,
        salary_score=salary_score,
        experience_status=experience_status,
        salary_status=salary_status,
    )


def _build_narrative_payload(
    offer: OfferContext,
    parsed_cv: ParsedCV,
    github_verification: GitHubVerification,
    breakdown: MatchingBreakdown,
) -> dict[str, Any]:
    """Przygotowuje zanonimizowany wsad JSON (bez PII) dla promptu Agenta 3."""
    return {
        "offer": {
            "title": offer.title,
            "description_excerpt": offer.description[:500],
            "experience_level": offer.experience_level,
            "required_skills": offer.required_skills,
            "salary_min_pln": offer.salary_min,
            "salary_max_pln": offer.salary_max,
        },
        "deterministic_scoring": {
            "matching_score": breakdown.matching_score,
            "matched_skills": breakdown.matched_skills,
            "missing_skills": breakdown.missing_skills,
            "extra_skills": breakdown.extra_skills,
            "confirmed_required_skills_on_github": breakdown.confirmed_required_skills,
            "skills_component_pct": round(breakdown.skills_score * 100),
            "github_component_pct": round(breakdown.github_score * 100),
            "experience_component_pct": round(breakdown.experience_score * 100),
            "salary_component_pct": (
                round(breakdown.salary_score * 100) if breakdown.salary_score is not None else None
            ),
            "experience_status": breakdown.experience_status,
            "salary_status": breakdown.salary_status,
        },
        "candidate_facts": {
            "experience_years": parsed_cv.experience_years,
            "roles_count": len(parsed_cv.experience),
            "roles_summary": [
                {"role": item.role, "duration": item.duration}
                for item in parsed_cv.experience[:5]
            ],
            "expected_salary_pln": parsed_cv.expected_salary,
        },
        "github_verification": {
            "status": github_verification.status,
            "public_repos_count": github_verification.public_repos_count,
            "total_stars": github_verification.total_stars,
            "recent_commits_count": github_verification.recent_commits_count,
            "top_languages": github_verification.top_languages,
            "confirmed_skills": github_verification.confirmed_skills,
            "unconfirmed_claims": github_verification.unconfirmed_claims,
            "discrepancies": github_verification.discrepancies,
        },
    }


def _validate_narrative(raw_response: Any) -> _MatchingNarrative:
    """Waliduje odpowiedź modelu LLM jako `_MatchingNarrative`."""
    if isinstance(raw_response, _MatchingNarrative):
        return raw_response
    if isinstance(raw_response, str):
        return _MatchingNarrative.model_validate_json(raw_response)
    return _MatchingNarrative.model_validate(raw_response)


def run_matching_agent(
    offer: OfferContext,
    parsed_cv: ParsedCV,
    github_verification: GitHubVerification,
    *,
    llm_runnable: Runnable[Any, Any] | None = None,
) -> MatchingResult:
    """Uruchamia Agenta 3: deterministyczny scoring + uzasadnienie z lokalnego LLM.

    Model LLM generuje wyłącznie `experience_fit`, `salary_fit` i `matching_rationale`;
    `matching_score` oraz listy kompetencji pochodzą w 100% z `compute_matching_breakdown`.
    """
    breakdown = compute_matching_breakdown(offer, parsed_cv, github_verification)
    payload = _build_narrative_payload(offer, parsed_cv, github_verification, breakdown)

    messages = [
        SystemMessage(content=_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                "Na podstawie poniższych danych JSON przygotuj zwięzłe uzasadnienie po polsku.\n"
                f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
            )
        ),
    ]

    model = llm_runnable or get_structured_model(_MatchingNarrative, temperature=0.0)
    narrative = _validate_narrative(model.invoke(messages))

    logger.info(
        "Agent 3 (offer_id=%s): score=%d, matched=%d, missing=%d, extra=%d, github=%s.",
        offer.offer_id,
        breakdown.matching_score,
        len(breakdown.matched_skills),
        len(breakdown.missing_skills),
        len(breakdown.extra_skills),
        github_verification.status,
    )

    return MatchingResult(
        matching_score=breakdown.matching_score,
        matched_skills=breakdown.matched_skills,
        missing_skills=breakdown.missing_skills,
        extra_skills=breakdown.extra_skills,
        experience_fit=narrative.experience_fit.strip(),
        salary_fit=narrative.salary_fit.strip(),
        matching_rationale=narrative.matching_rationale.strip(),
    )
