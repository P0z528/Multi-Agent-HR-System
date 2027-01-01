from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlparse

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable, RunnableLambda

from app.agents.llm import _strict_json_schema, get_chat_model
from app.agents.schemas import EducationItem, ExperienceItem, ParsedCV

logger = logging.getLogger(__name__)

MAX_CV_CHARS = 12000

_PLACEHOLDER_VALUES = frozenset({"none", "null", "n/a", "na", "brak", "nie podano", "-", "—"})
_GITHUB_RESERVED_SEGMENTS = frozenset(
    {
        "about",
        "enterprise",
        "explore",
        "features",
        "login",
        "marketplace",
        "orgs",
        "pricing",
        "settings",
        "signup",
        "topics",
    }
)
_GITHUB_URL_IN_TEXT_RE = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9-]+)(?:/[A-Za-z0-9_.-]+)?",
    re.IGNORECASE,
)
_GITHUB_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_WHITESPACE_RE = re.compile(r"\s+")
_TRAILING_VERSION_RE = re.compile(r"\s+v?\d+(?:\.\d+)*$")
_SKILL_QUALIFIER_RE = re.compile(
    r"\s*\((?:podstawy|podstawowy|zaawansowany|średniozaawansowany|basic|basics|beginner|intermediate|advanced)\)\s*",
    re.IGNORECASE,
)
_LEADING_QUALIFIER_RE = re.compile(r"^(?:podstawy|znajomość|obsługa)\s+", re.IGNORECASE)
_PAREN_SPLIT_RE = re.compile(r"^(.+?)\s*\(([^()]+)\)$")

_CANONICAL_SKILLS: dict[str, str] = {
    "py": "Python",
    "python": "Python",
    "python3": "Python",
    "python 3": "Python",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ecmascript": "JavaScript",
    "es6": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "postgres": "PostgreSQL",
    "psql": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mariadb": "MySQL",
    "sqlite": "SQLite",
    "mongo": "MongoDB",
    "mongodb": "MongoDB",
    "redis": "Redis",
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "react js": "React",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "next js": "Next.js",
    "vue": "Vue.js",
    "vuejs": "Vue.js",
    "vue.js": "Vue.js",
    "vue js": "Vue.js",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "node js": "Node.js",
    "docker": "Docker",
    "docker-compose": "Docker Compose",
    "docker compose": "Docker Compose",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "tailwind css": "Tailwind CSS",
    "rest": "REST API",
    "rest api": "REST API",
    "restful": "REST API",
    "restful api": "REST API",
    "fastapi": "FastAPI",
    "fast api": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "sqlalchemy": "SQLAlchemy",
    "sql alchemy": "SQLAlchemy",
    "alembic": "Alembic",
    "pydantic": "Pydantic",
    "pydantic v2": "Pydantic",
    "celery": "Celery",
    "pytest": "pytest",
    "vitest": "Vitest",
    "playwright": "Playwright",
    "httpx": "httpx",
    "langchain": "LangChain",
    "lang chain": "LangChain",
    "langgraph": "LangGraph",
    "lang graph": "LangGraph",
    "ollama": "Ollama",
    "pymupdf": "PyMuPDF",
    "c#": "C#",
    "csharp": "C#",
    "c++": "C++",
    "cpp": "C++",
    ".net": ".NET",
    "dotnet": ".NET",
    ".net core": ".NET",
    "go": "Go",
    "golang": "Go",
    "c": "C",
    "java": "Java",
    "kotlin": "Kotlin",
    "android sdk": "Android SDK",
    "jetpack compose": "Jetpack Compose",
    "sql": "SQL",
    "bash": "Bash",
    "linux": "Linux",
    "git": "Git",
    "github": "GitHub",
    "github actions": "GitHub Actions",
    "gh actions": "GitHub Actions",
    "gitlab ci": "GitLab CI",
    "cicd": "CI/CD",
    "ci cd": "CI/CD",
    "ci/cd": "CI/CD",
    "html": "HTML",
    "html5": "HTML",
    "css": "CSS",
    "css3": "CSS",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "GCP",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "terraform": "Terraform",
    "ansible": "Ansible",
    "helm": "Helm",
    "prometheus": "Prometheus",
    "grafana": "Grafana",
    "kafka": "Kafka",
    "rabbitmq": "RabbitMQ",
    "sklearn": "scikit-learn",
    "scikit-learn": "scikit-learn",
    "tanstack table": "TanStack Table",
    "vite": "Vite",
    "ruff": "ruff",
    "eslint": "ESLint",
}

_SYSTEM_PROMPT = """\
Jesteś Agentem 1 (parsingowym) w systemie wspomagania rekrutacji.
Twoim zadaniem jest dokładne wyodrębnienie ustrukturyzowanych danych z tekstu CV (PL lub EN)
zgodnie ze schematem JSON `ParsedCV`.

Zasady bezwzględne:
1. Wyciągaj WYŁĄCZNIE fakty jawnie zapisane w tekście CV. Nie zgaduj ani nie dopisuj danych.
2. Gdy jakiejś informacji brakuje, użyj `null` (dla pól opcjonalnych) lub `[]` (dla list).
   Nigdy nie wpisuj tekstów zastępczych typu "brak", "N/A", "none" ani "null" jako napis.
3. `full_name`: imię i nazwisko kandydata (lub "Nieznany kandydat", jeśli brak).
4. `skills`: lista pojedynczych, konkretnych umiejętności, narzędzi i technologii z całego CV
   (również z tabel i opisów projektów), bez duplikatów. Każdy element ma być JEDNĄ krótką
   nazwą (np. `"Docker"`, `"PostgreSQL"`, `"Redis"`), nigdy grupą z dwukropkiem czy przecinkami
   (nie `"Containers: Docker, Helm"`) i bez dopisków poziomu typu `"(podstawy)"`.
5. `experience_years`: łączna szacowana liczba lat doświadczenia zawodowego jako liczba zmiennoprzecinkowa
   (lub `null`, jeśli nie wynika z CV).
6. `expected_salary`: oczekiwane wynagrodzenie miesięczne w PLN jako liczba całkowita. Jeśli w CV
   podano widełki (np. 7000-9000 PLN), wpisz środek przedziału jako int; jeśli brak kwoty, użyj `null`.
7. `github_url` i `github_username`: wyodrębnij wyłącznie, gdy CV zawiera profil lub repozytorium GitHub.
   `github_username` to sam login właściciela (bez `https://github.com/`, bez `@` i bez nazwy repozytorium).
8. `other_links`: pozostałe linki (np. LinkedIn, portfolio, blog, Google Play) bez duplikowania GitHuba.
9. `education` i `experience`: zachowaj faktyczne nazwy uczelni, firm, stanowisk, okresy oraz najważniejsze punkty.
"""


def _clean_optional_str(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = _WHITESPACE_RE.sub(" ", value).strip()
    if not cleaned or cleaned.lower() in _PLACEHOLDER_VALUES:
        return None
    return cleaned


def _is_valid_github_username(candidate: str) -> bool:
    if not candidate or "--" in candidate:
        return False
    lowered = candidate.lower()
    if lowered in _PLACEHOLDER_VALUES or lowered in _GITHUB_RESERVED_SEGMENTS:
        return False
    return bool(_GITHUB_USERNAME_RE.match(candidate))


def _extract_username_from_url(raw_url: str) -> str | None:
    cleaned = raw_url.strip()
    if not cleaned or cleaned.lower() in _PLACEHOLDER_VALUES:
        return None
    normalized_url = cleaned if "://" in cleaned else f"https://{cleaned}"
    parsed = urlparse(normalized_url)
    host = (parsed.hostname or "").lower()
    if host not in {"github.com", "www.github.com"}:
        return None
    segments = [segment.strip() for segment in parsed.path.split("/") if segment.strip()]
    if not segments:
        return None
    candidate = segments[0].lstrip("@")
    if _is_valid_github_username(candidate):
        return candidate
    return None


def _normalize_github(
    github_url: str | None,
    github_username: str | None,
    other_links: list[str],
    raw_text: str,
) -> tuple[str | None, str | None, list[str]]:
    resolved_username: str | None = None

    cleaned_username = _clean_optional_str(github_username)
    if cleaned_username:
        if "github.com" in cleaned_username.lower():
            resolved_username = _extract_username_from_url(cleaned_username)
        else:
            candidate = cleaned_username.lstrip("@").strip("/")
            if _is_valid_github_username(candidate):
                resolved_username = candidate

    cleaned_url = _clean_optional_str(github_url)
    if resolved_username is None and cleaned_url:
        resolved_username = _extract_username_from_url(cleaned_url)

    if resolved_username is None:
        for link in other_links:
            extracted = _extract_username_from_url(link)
            if extracted:
                resolved_username = extracted
                break

    if resolved_username is None:
        for match in _GITHUB_URL_IN_TEXT_RE.finditer(raw_text):
            candidate = match.group(1).lstrip("@")
            if _is_valid_github_username(candidate):
                resolved_username = candidate
                break

    if resolved_username is None:
        return None, None, _dedupe_links(other_links, excluded_username=None)

    normalized_url = f"https://github.com/{resolved_username}"
    filtered_links = _dedupe_links(other_links, excluded_username=resolved_username)
    return normalized_url, resolved_username, filtered_links


def _dedupe_links(links: list[str], *, excluded_username: str | None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw_link in links:
        cleaned = _clean_optional_str(raw_link)
        if not cleaned:
            continue
        if excluded_username is not None:
            extracted = _extract_username_from_url(cleaned)
            if extracted and extracted.lower() == excluded_username.lower():
                continue
        key = cleaned.rstrip("/").lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def normalize_skill_name(skill: str) -> str:
    cleaned = _WHITESPACE_RE.sub(" ", skill.strip(" ,;:-•")).strip()
    if not cleaned:
        return ""
    cleaned = _SKILL_QUALIFIER_RE.sub(" ", cleaned).strip()
    cleaned = _LEADING_QUALIFIER_RE.sub("", cleaned).strip()
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered in _CANONICAL_SKILLS:
        return _CANONICAL_SKILLS[lowered]
    without_version = _TRAILING_VERSION_RE.sub("", lowered).strip()
    if without_version in _CANONICAL_SKILLS:
        return _CANONICAL_SKILLS[without_version]
    return cleaned


def _expand_skill_tokens(raw_skill: str) -> list[str]:
    cleaned = _WHITESPACE_RE.sub(" ", raw_skill).strip()
    if not cleaned:
        return []
    if ":" in cleaned:
        _, remainder = cleaned.split(":", 1)
        if remainder.strip():
            cleaned = remainder.strip()
    parts = [part.strip() for part in cleaned.split(",") if part.strip()]
    expanded: list[str] = []
    for part in parts:
        match = _PAREN_SPLIT_RE.match(part)
        if match:
            outer = match.group(1).strip()
            inner = match.group(2).strip()
            if inner.lower() in _CANONICAL_SKILLS:
                if outer.lower() in _CANONICAL_SKILLS:
                    expanded.append(outer)
                expanded.append(inner)
                continue
        expanded.append(part)
    return expanded


def _normalize_skills(skills: list[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in skills:
        for token in _expand_skill_tokens(raw):
            canonical = normalize_skill_name(token)
            if not canonical or canonical.lower() in _PLACEHOLDER_VALUES:
                continue
            key = canonical.lower()
            if key not in seen:
                seen.add(key)
                normalized.append(canonical)
    return normalized


def _normalize_education(items: list[EducationItem]) -> list[EducationItem]:
    normalized: list[EducationItem] = []
    for item in items:
        school = _clean_optional_str(item.school)
        if not school:
            continue
        normalized.append(
            EducationItem(
                school=school,
                degree=_clean_optional_str(item.degree),
                field=_clean_optional_str(item.field),
                years=_clean_optional_str(item.years),
            )
        )
    return normalized


def _normalize_experience(items: list[ExperienceItem]) -> list[ExperienceItem]:
    normalized: list[ExperienceItem] = []
    for item in items:
        company = _clean_optional_str(item.company)
        role = _clean_optional_str(item.role)
        if not company or not role:
            continue
        highlights: list[str] = []
        seen_hl: set[str] = set()
        for raw_hl in item.highlights:
            hl = _clean_optional_str(raw_hl)
            if hl and hl.lower() not in seen_hl:
                seen_hl.add(hl.lower())
                highlights.append(hl.lstrip("-• ").strip())
        normalized.append(
            ExperienceItem(
                company=company,
                role=role,
                duration=_clean_optional_str(item.duration),
                highlights=[h for h in highlights if h],
            )
        )
    return normalized


def normalize_parsed_cv(parsed_cv: ParsedCV, raw_text: str = "") -> ParsedCV:
    full_name = _clean_optional_str(parsed_cv.full_name) or "Nieznany kandydat"

    email = _clean_optional_str(parsed_cv.email)
    if email is not None:
        email = email.lower()
        if "@" not in email:
            email = None

    phone = _clean_optional_str(parsed_cv.phone)
    summary = _clean_optional_str(parsed_cv.summary)
    skills = _normalize_skills(parsed_cv.skills)

    experience_years = parsed_cv.experience_years
    if experience_years is not None:
        experience_years = round(experience_years, 1) if experience_years >= 0 else None

    expected_salary = parsed_cv.expected_salary
    if expected_salary is not None and expected_salary <= 0:
        expected_salary = None

    github_url, github_username, other_links = _normalize_github(
        parsed_cv.github_url,
        parsed_cv.github_username,
        parsed_cv.other_links,
        raw_text,
    )

    return ParsedCV(
        full_name=full_name,
        email=email,
        phone=phone,
        summary=summary,
        skills=skills,
        experience_years=experience_years,
        expected_salary=expected_salary,
        education=_normalize_education(parsed_cv.education),
        experience=_normalize_experience(parsed_cv.experience),
        github_url=github_url,
        github_username=github_username,
        other_links=other_links,
    )


def _validate_parsed_cv(raw_response: Any) -> ParsedCV:
    if isinstance(raw_response, ParsedCV):
        return raw_response
    if isinstance(raw_response, str):
        return ParsedCV.model_validate_json(raw_response)
    return ParsedCV.model_validate(raw_response)


def _default_parsing_runnable() -> Runnable[Any, ParsedCV]:
    chat_model = get_chat_model(temperature=0.0)
    strict_schema = _strict_json_schema(ParsedCV)
    return chat_model.with_structured_output(
        strict_schema,
        method="json_schema",
    ) | RunnableLambda(ParsedCV.model_validate)


def run_parsing_agent(
    raw_text: str,
    *,
    llm_runnable: Runnable[Any, Any] | None = None,
) -> ParsedCV:
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Tekst CV przekazany do Agenta 1 jest pusty.")

    prepared_text = raw_text.strip()
    if len(prepared_text) > MAX_CV_CHARS:
        prepared_text = prepared_text[:MAX_CV_CHARS]

    messages = [
        SystemMessage(content=_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                "Wyodrębnij ustrukturyzowane dane z poniższego tekstu CV:\n\n"
                f"{prepared_text}"
            )
        ),
    ]

    runnable = llm_runnable or _default_parsing_runnable()
    raw_parsed = _validate_parsed_cv(runnable.invoke(messages))
    normalized = normalize_parsed_cv(raw_parsed, raw_text=prepared_text)

    logger.info(
        "Agent 1: raw_chars=%d, skills=%d, education=%d, experience=%d, has_github=%s.",
        len(prepared_text),
        len(normalized.skills),
        len(normalized.education),
        len(normalized.experience),
        normalized.github_username is not None,
    )
    return normalized
