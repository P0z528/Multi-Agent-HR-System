"""Orkiestracja wieloagentowa analizy CV oparta o LangGraph (`StateGraph`).

Graf uruchamia cztery etapy analizy sekwencyjnie (bez równoległego obciążania
lokalnego serwera Ollama):
1. `parsing` - ekstrakcja tekstu z pliku CV oraz Agent 1 (parsingowy),
2. `verification` - warunkowy Agent 2 (weryfikacja publicznego profilu GitHub),
3. `matching` - Agent 3 (dopasowanie kandydata do wymagań oferty),
4. `reporting` - Agent 4 (końcowa synteza raportu dla rekrutera).

Moduł zapewnia obsługę wyjątków w każdym węźle, mechanizm ponawiania prób
(`retry`) przy błędach walidacji JSON z LLM, zbieranie niekrytycznych ostrzeżeń
(`warnings`) oraz pełny brak danych osobowych (PII) w logach.
"""

from __future__ import annotations

import json
import logging
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict, TypeVar
from urllib.parse import urlparse

from langchain_core.exceptions import OutputParserException
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ValidationError

from app.agents.schemas import (
    AnalysisGraphOutput,
    CandidateReportPayload,
    GitHubVerification,
    MatchingResult,
    OfferContext,
    ParsedCV,
)
from app.config import ollama_model

logger = logging.getLogger(__name__)

DEFAULT_JSON_MAX_RETRIES = 2
RETRYABLE_JSON_ERRORS = (ValidationError, json.JSONDecodeError, OutputParserException)

_GITHUB_PLACEHOLDER_VALUES = {"none", "null", "n/a", "na", "brak", "-"}
_GITHUB_RESERVED_SEGMENTS = {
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
_GITHUB_URL_PATTERN = re.compile(r"https?://(?:www\.)?github\.com/([A-Za-z0-9-]+)", re.IGNORECASE)
_GITHUB_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")

SchemaT = TypeVar("SchemaT", bound=BaseModel)
ResultT = TypeVar("ResultT")


class AnalysisGraphError(RuntimeError):
    """Krytyczny błąd wykonania grafu analizy CV zapisany w stanie grafu."""

    def __init__(
        self,
        message: str,
        *,
        node: str,
        warnings: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.node = node
        self.warnings = list(warnings or [])


class JsonOutputRetryExhaustedError(AnalysisGraphError):
    """Błąd zgłaszany po wyczerpaniu prób parsowania JSON zwróconego przez LLM."""


class AnalysisGraphState(TypedDict, total=False):
    """Współdzielony stan przekazywany między węzłami grafu LangGraph."""

    file_path: Path
    offer: OfferContext
    model_name: str
    raw_text: str
    parsed_cv: ParsedCV
    github_verification: GitHubVerification
    matching_result: MatchingResult
    report_summary: CandidateReportPayload
    warnings: Annotated[list[str], operator.add]
    error: str | None
    failed_node: str | None
    error_kind: Literal["json_retry_exhausted", "node_error"] | None


def _stub_extract_text(file_path: Path) -> str:
    """Zaślepka ekstraktora tekstu z pliku CV do czasu wpięcia `extractor.py`."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError("Nie znaleziono pliku CV do analizy.")

    raw_bytes = path.read_bytes()
    if not raw_bytes:
        raise ValueError("Plik CV jest pusty.")

    try:
        decoded = raw_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        return "Stub CV text extracted from binary document. Skills: Python, FastAPI, Docker."

    if not decoded:
        raise ValueError("Plik CV nie zawiera treści tekstowej.")

    return decoded


def _stub_parse_cv(raw_text: str) -> ParsedCV:
    """Zaślepka Agenta 1 (parsingowego) zwracająca poprawny obiekt `ParsedCV`."""
    match = _GITHUB_URL_PATTERN.search(raw_text)
    github_username = match.group(1) if match else None
    github_url = f"https://github.com/{github_username}" if github_username else None

    return ParsedCV(
        full_name="Kandydat Testowy (Stub)",
        summary="Dane wygenerowane przez zaślepkę Agenta 1.",
        skills=["Python", "FastAPI", "Docker"],
        experience_years=3.0,
        github_url=github_url,
        github_username=github_username,
    )


def _stub_verify_github(parsed_cv: ParsedCV) -> GitHubVerification:
    """Zaślepka Agenta 2 (weryfikacyjnego) zwracająca poprawny `GitHubVerification`."""
    username = _extract_github_username(parsed_cv)
    if not username:
        return GitHubVerification(
            status="NOT_PROVIDED",
            verification_note="Kandydat nie podał profilu GitHub w CV.",
        )

    confirmed = [skill for skill in parsed_cv.skills if skill.lower() in {"python", "docker"}]
    return GitHubVerification(
        status="VERIFIED",
        username=username,
        public_repos_count=5,
        total_stars=12,
        recent_commits_count=18,
        top_languages=["Python"],
        confirmed_skills=confirmed,
        unconfirmed_claims=[skill for skill in parsed_cv.skills if skill not in confirmed],
        discrepancies=[],
        verification_note="Weryfikacja wykonana przez zaślepkę Agenta 2.",
    )


def _stub_match_candidate(
    offer: OfferContext,
    parsed_cv: ParsedCV,
    github_verification: GitHubVerification,
) -> MatchingResult:
    """Zaślepka Agenta 3 (dopasowującego) wyliczająca wstępne dopasowanie."""
    candidate_skills = {skill.strip().lower(): skill for skill in parsed_cv.skills if skill.strip()}
    required_normalized = {
        skill.strip().lower(): skill for skill in offer.required_skills if skill.strip()
    }

    matched = [
        label for key, label in required_normalized.items() if key in candidate_skills
    ]
    missing = [
        label for key, label in required_normalized.items() if key not in candidate_skills
    ]
    extra = [
        label for key, label in candidate_skills.items() if key not in required_normalized
    ]

    if required_normalized:
        score = round((len(matched) / len(required_normalized)) * 100)
    else:
        score = 50

    return MatchingResult(
        matching_score=max(0, min(100, score)),
        matched_skills=matched,
        missing_skills=missing,
        extra_skills=extra,
        experience_fit="Ocena wstępna wygenerowana przez zaślepkę Agenta 3.",
        salary_fit="Brak pełnych danych finansowych (zaślepka Agenta 3).",
        matching_rationale=(
            f"Wstępne dopasowanie (zaślepka Agenta 3), status GitHub: "
            f"{github_verification.status}."
        ),
    )


def _stub_build_report(
    offer: OfferContext,
    parsed_cv: ParsedCV,
    github_verification: GitHubVerification,
    matching_result: MatchingResult,
) -> CandidateReportPayload:
    """Zaślepka Agenta 4 (raportującego) składająca końcowy raport kandydata."""
    if matching_result.matching_score >= 75:
        recommendation: Literal["INVITE", "CONSIDER", "REJECT"] = "INVITE"
    elif matching_result.matching_score >= 45:
        recommendation = "CONSIDER"
    else:
        recommendation = "REJECT"

    strengths = (
        [f"Dopasowane kompetencje: {', '.join(matching_result.matched_skills)}."]
        if matching_result.matched_skills
        else ["Złożona aplikacja wymaga dalszej weryfikacji merytorycznej."]
    )
    weaknesses = (
        [f"Brakujące wymagane kompetencje: {', '.join(matching_result.missing_skills)}."]
        if matching_result.missing_skills
        else []
    )
    if github_verification.status != "VERIFIED":
        weaknesses.append(f"Profil GitHub niezweryfikowany ({github_verification.status}).")

    return CandidateReportPayload(
        review_summary=(
            f"Raport wstępny (zaślepka Agenta 4) dla stanowiska '{offer.title}'. "
            f"Wynik dopasowania: {matching_result.matching_score}%. "
            f"Status weryfikacji GitHub: {github_verification.status}."
        ),
        strengths=strengths,
        weaknesses=weaknesses,
        recommendation=recommendation,
    )


@dataclass(frozen=True)
class AgentHandlers:
    """Zbiór funkcji realizujących poszczególne kroki grafu (ułatwia testy i wpinanie agentów)."""

    extract_text: Callable[[Path], str] = _stub_extract_text
    parse_cv: Callable[[str], ParsedCV] = _stub_parse_cv
    verify_github: Callable[[ParsedCV], GitHubVerification] = _stub_verify_github
    match_candidate: Callable[
        [OfferContext, ParsedCV, GitHubVerification],
        MatchingResult,
    ] = _stub_match_candidate
    build_report: Callable[
        [OfferContext, ParsedCV, GitHubVerification, MatchingResult],
        CandidateReportPayload,
    ] = _stub_build_report


def _is_valid_github_username(candidate: str) -> bool:
    """Sprawdza, czy napis spełnia zasady składni loginu GitHub (bez spacji, `/` i `--`)."""
    if not candidate or "--" in candidate:
        return False
    lowered = candidate.lower()
    if lowered in _GITHUB_PLACEHOLDER_VALUES or lowered in _GITHUB_RESERVED_SEGMENTS:
        return False
    return bool(_GITHUB_USERNAME_PATTERN.match(candidate))


def _extract_username_from_url(raw_url: str) -> str | None:
    """Wydobywa login użytkownika z poprawnego URL-a profilu GitHub."""
    normalized_url = raw_url if "://" in raw_url else f"https://{raw_url}"
    parsed = urlparse(normalized_url)
    host = (parsed.hostname or "").lower()
    if host not in {"github.com", "www.github.com"}:
        return None

    segments = [segment.strip() for segment in parsed.path.split("/") if segment.strip()]
    if not segments:
        return None

    candidate = segments[0].lstrip("@")
    if not _is_valid_github_username(candidate):
        return None
    return candidate


def _extract_github_username(parsed_cv: ParsedCV) -> str | None:
    """Wydobywa znormalizowany login GitHub z `github_username` lub `github_url`."""
    raw_username = (parsed_cv.github_username or "").strip()
    if raw_username and raw_username.lower() not in _GITHUB_PLACEHOLDER_VALUES:
        if "github.com" in raw_username.lower():
            extracted = _extract_username_from_url(raw_username)
            if extracted:
                return extracted
        else:
            cleaned = raw_username.lstrip("@").strip("/")
            if _is_valid_github_username(cleaned):
                return cleaned

    raw_url = (parsed_cv.github_url or "").strip()
    if not raw_url or raw_url.lower() in _GITHUB_PLACEHOLDER_VALUES:
        return None
    return _extract_username_from_url(raw_url)


def _ensure_model(value: Any, model_cls: type[SchemaT]) -> SchemaT:
    """Waliduje wynik agenta względem docelowego schematu Pydantic."""
    if isinstance(value, model_cls):
        return value
    if isinstance(value, str):
        return model_cls.model_validate_json(value)
    return model_cls.model_validate(value)


def _call_with_json_retry(
    node_name: str,
    fn: Callable[[], ResultT],
    *,
    max_retries: int,
    offer_id: str,
) -> tuple[ResultT, list[str]]:
    """Wywołuje krok agenta z ponawianiem prób przy błędach parsowania lub walidacji JSON."""
    total_attempts = max(1, max_retries + 1)

    for attempt in range(1, total_attempts + 1):
        try:
            result = fn()
        except RETRYABLE_JSON_ERRORS as exc:
            logger.warning(
                "Węzeł %s (offer_id=%s): błąd parsowania JSON (%s), próba %d/%d.",
                node_name,
                offer_id,
                type(exc).__name__,
                attempt,
                total_attempts,
            )
            if attempt == total_attempts:
                raise JsonOutputRetryExhaustedError(
                    (
                        f"Węzeł '{node_name}' nie zwrócił poprawnego formatu JSON "
                        f"po {total_attempts} próbach ({type(exc).__name__})."
                    ),
                    node=node_name,
                ) from exc
        else:
            warnings: list[str] = []
            if attempt > 1:
                warnings.append(
                    f"Węzeł '{node_name}' wymagał ponowienia próby po błędzie parsowania JSON "
                    f"(udana próba {attempt}/{total_attempts})."
                )
            return result, warnings

    raise AssertionError("Unreachable retry loop end.")


def _safe_error_message(node_name: str, exc: Exception) -> str:
    """Buduje bezpieczny komunikat błędu dla stanu grafu bez ujawniania danych osobowych."""
    if isinstance(exc, AnalysisGraphError):
        return str(exc)
    if isinstance(exc, FileNotFoundError):
        return "Nie znaleziono pliku CV do analizy."
    if isinstance(exc, ValueError) and not isinstance(exc, RETRYABLE_JSON_ERRORS):
        cleaned = str(exc).strip()
        if cleaned:
            return cleaned[:300]
        return f"Błąd danych wejściowych w węźle '{node_name}'."
    return f"Błąd wykonania w węźle '{node_name}' ({type(exc).__name__})."


def _error_kind(exc: Exception) -> Literal["json_retry_exhausted", "node_error"]:
    """Klasyfikuje błąd krytyczny węzła na potrzeby ponownego zgłoszenia po wyjściu z grafu."""
    if isinstance(exc, JsonOutputRetryExhaustedError):
        return "json_retry_exhausted"
    return "node_error"


def build_analysis_graph(
    handlers: AgentHandlers | None = None,
    *,
    max_json_retries: int = DEFAULT_JSON_MAX_RETRIES,
):
    """Buduje i kompiluje skierowany graf `StateGraph` z 4 sekwencyjnymi węzłami."""
    resolved_handlers = handlers or AgentHandlers()

    def parsing_node(state: AnalysisGraphState) -> dict[str, Any]:
        """Węzeł 1: odczyt tekstu z CV i ekstrakcja ustrukturyzowanych danych (Agent 1)."""
        offer_id = state["offer"].offer_id
        warnings: list[str] = []

        try:
            raw_text = resolved_handlers.extract_text(Path(state["file_path"]))
            if not isinstance(raw_text, str) or not raw_text.strip():
                raise ValueError("Nie udało się wyodrębnić treści tekstowej z pliku CV.")

            parsed_cv, retry_warnings = _call_with_json_retry(
                "parsing",
                lambda: _ensure_model(resolved_handlers.parse_cv(raw_text), ParsedCV),
                max_retries=max_json_retries,
                offer_id=offer_id,
            )
            warnings.extend(retry_warnings)
        except Exception as exc:
            logger.error(
                "Węzeł parsing (offer_id=%s): błąd krytyczny (%s).",
                offer_id,
                type(exc).__name__,
            )
            return {
                "error": _safe_error_message("parsing", exc),
                "failed_node": "parsing",
                "error_kind": _error_kind(exc),
                "warnings": warnings,
            }

        github_username = _extract_github_username(parsed_cv)
        update: dict[str, Any] = {
            "raw_text": raw_text,
        }

        if github_username is not None:
            if parsed_cv.github_username != github_username:
                parsed_cv = parsed_cv.model_copy(update={"github_username": github_username})
            update["parsed_cv"] = parsed_cv
        else:
            if parsed_cv.github_username is not None:
                parsed_cv = parsed_cv.model_copy(update={"github_username": None})
            update["parsed_cv"] = parsed_cv
            update["github_verification"] = GitHubVerification(
                status="NOT_PROVIDED",
                verification_note="Kandydat nie podał profilu GitHub w CV.",
            )
            warnings.append("Pominięto weryfikację GitHub: kandydat nie podał profilu w CV.")

        update["warnings"] = warnings

        logger.info(
            "Węzeł parsing (offer_id=%s): zakończono, has_github=%s.",
            offer_id,
            github_username is not None,
        )
        return update

    def verification_node(state: AnalysisGraphState) -> dict[str, Any]:
        """Węzeł 2: warunkowa weryfikacja publicznego profilu GitHub (Agent 2)."""
        offer_id = state["offer"].offer_id
        parsed_cv = state["parsed_cv"]
        warnings: list[str] = []

        try:
            verification, retry_warnings = _call_with_json_retry(
                "verification",
                lambda: _ensure_model(
                    resolved_handlers.verify_github(parsed_cv),
                    GitHubVerification,
                ),
                max_retries=max_json_retries,
                offer_id=offer_id,
            )
            warnings.extend(retry_warnings)
        except Exception as exc:
            logger.warning(
                "Węzeł verification (offer_id=%s): błąd weryfikacji (%s), analiza kontynuowana.",
                offer_id,
                type(exc).__name__,
            )
            warnings.append(
                "Weryfikacja GitHub zakończyła się błędem - analiza kontynuowana bez danych "
                "z GitHuba."
            )
            return {
                "github_verification": GitHubVerification(
                    status="API_ERROR",
                    username=parsed_cv.github_username,
                    verification_note=(
                        "Nie udało się zweryfikować profilu GitHub z powodu błędu komunikacji."
                    ),
                ),
                "warnings": warnings,
            }

        if verification.status == "NOT_FOUND":
            warnings.append(
                "Nie znaleziono publicznego profilu GitHub kandydata - analiza kontynuowana "
                "bez danych z GitHuba."
            )
        elif verification.status == "API_ERROR":
            warnings.append(
                "Wystąpił błąd podczas komunikacji z GitHub API - analiza kontynuowana "
                "bez danych z GitHuba."
            )

        logger.info(
            "Węzeł verification (offer_id=%s): zakończono ze statusem %s.",
            offer_id,
            verification.status,
        )
        return {
            "github_verification": verification,
            "warnings": warnings,
        }

    def matching_node(state: AnalysisGraphState) -> dict[str, Any]:
        """Węzeł 3: ocena dopasowania kandydata do wymagań oferty (Agent 3)."""
        offer = state["offer"]
        parsed_cv = state["parsed_cv"]
        github_verification = state.get("github_verification") or GitHubVerification(
            status="NOT_PROVIDED",
            verification_note="Kandydat nie podał profilu GitHub w CV.",
        )
        warnings: list[str] = []

        try:
            matching_result, retry_warnings = _call_with_json_retry(
                "matching",
                lambda: _ensure_model(
                    resolved_handlers.match_candidate(offer, parsed_cv, github_verification),
                    MatchingResult,
                ),
                max_retries=max_json_retries,
                offer_id=offer.offer_id,
            )
            warnings.extend(retry_warnings)
        except Exception as exc:
            logger.error(
                "Węzeł matching (offer_id=%s): błąd krytyczny (%s).",
                offer.offer_id,
                type(exc).__name__,
            )
            return {
                "error": _safe_error_message("matching", exc),
                "failed_node": "matching",
                "error_kind": _error_kind(exc),
                "warnings": warnings,
            }

        logger.info(
            "Węzeł matching (offer_id=%s): zakończono, matching_score=%d.",
            offer.offer_id,
            matching_result.matching_score,
        )
        return {
            "github_verification": github_verification,
            "matching_result": matching_result,
            "warnings": warnings,
        }

    def reporting_node(state: AnalysisGraphState) -> dict[str, Any]:
        """Węzeł 4: wygenerowanie końcowego raportu rekrutacyjnego (Agent 4)."""
        offer = state["offer"]
        parsed_cv = state["parsed_cv"]
        github_verification = state["github_verification"]
        matching_result = state["matching_result"]
        warnings: list[str] = []

        try:
            report_summary, retry_warnings = _call_with_json_retry(
                "reporting",
                lambda: _ensure_model(
                    resolved_handlers.build_report(
                        offer,
                        parsed_cv,
                        github_verification,
                        matching_result,
                    ),
                    CandidateReportPayload,
                ),
                max_retries=max_json_retries,
                offer_id=offer.offer_id,
            )
            warnings.extend(retry_warnings)
        except Exception as exc:
            logger.error(
                "Węzeł reporting (offer_id=%s): błąd krytyczny (%s).",
                offer.offer_id,
                type(exc).__name__,
            )
            return {
                "error": _safe_error_message("reporting", exc),
                "failed_node": "reporting",
                "error_kind": _error_kind(exc),
                "warnings": warnings,
            }

        logger.info(
            "Węzeł reporting (offer_id=%s): zakończono, recommendation=%s.",
            offer.offer_id,
            report_summary.recommendation,
        )
        return {
            "report_summary": report_summary,
            "warnings": warnings,
        }

    def route_after_parsing(
        state: AnalysisGraphState,
    ) -> Literal["verification", "matching", "__end__"]:
        """Kieruje przepływ po parsowaniu: błąd -> END, jest GitHub -> Agent 2, brak -> Agent 3."""
        if state.get("error"):
            return END
        parsed_cv = state.get("parsed_cv")
        if parsed_cv is not None and _extract_github_username(parsed_cv) is not None:
            return "verification"
        return "matching"

    def route_after_matching(state: AnalysisGraphState) -> Literal["reporting", "__end__"]:
        """Kieruje przepływ po dopasowaniu: błąd -> END, poprawny wynik -> Agent 4."""
        if state.get("error"):
            return END
        return "reporting"

    builder = StateGraph(AnalysisGraphState)
    builder.add_node("parsing", parsing_node)
    builder.add_node("verification", verification_node)
    builder.add_node("matching", matching_node)
    builder.add_node("reporting", reporting_node)

    builder.add_edge(START, "parsing")
    builder.add_conditional_edges(
        "parsing",
        route_after_parsing,
        {
            "verification": "verification",
            "matching": "matching",
            END: END,
        },
    )
    builder.add_edge("verification", "matching")
    builder.add_conditional_edges(
        "matching",
        route_after_matching,
        {
            "reporting": "reporting",
            END: END,
        },
    )
    builder.add_edge("reporting", END)

    return builder.compile()


def run_cv_analysis_graph(
    file_path: Path,
    offer: OfferContext,
    *,
    handlers: AgentHandlers | None = None,
    max_json_retries: int = DEFAULT_JSON_MAX_RETRIES,
    model_name: str | None = None,
) -> AnalysisGraphOutput:
    """Uruchamia sekwencyjny graf analizy CV i zwraca kompletny `AnalysisGraphOutput`.

    Funkcja stanowi punkt wejścia dla workera Celery (`run_analysis_pipeline`) oraz
    testów lokalnych. W przypadku błędu krytycznego w którymkolwiek z obowiązkowych
    węzłów zgłasza wyjątek `AnalysisGraphError` z nazwą węzła i bezpiecznym komunikatem.
    """
    validated_offer = (
        offer if isinstance(offer, OfferContext) else OfferContext.model_validate(offer)
    )
    resolved_model = model_name or ollama_model()

    graph = build_analysis_graph(handlers=handlers, max_json_retries=max_json_retries)
    final_state: AnalysisGraphState = graph.invoke(
        {
            "file_path": Path(file_path),
            "offer": validated_offer,
            "model_name": resolved_model,
            "warnings": [],
            "error": None,
            "failed_node": None,
            "error_kind": None,
        }
    )

    if final_state.get("error"):
        error_cls = (
            JsonOutputRetryExhaustedError
            if final_state.get("error_kind") == "json_retry_exhausted"
            else AnalysisGraphError
        )
        raise error_cls(
            final_state["error"] or "Nieznany błąd podczas analizy CV.",
            node=final_state.get("failed_node") or "unknown",
            warnings=final_state.get("warnings", []),
        )

    return AnalysisGraphOutput(
        parsed_cv=final_state["parsed_cv"],
        github_verification=final_state["github_verification"],
        matching_result=final_state["matching_result"],
        report_summary=final_state["report_summary"],
        model_name=resolved_model,
        warnings=final_state.get("warnings", []),
    )
