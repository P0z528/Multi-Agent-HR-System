"""Testy jednostkowe szkieletu grafu LangGraph (`app.agents.graph`)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from langchain_core.exceptions import OutputParserException
from langchain_core.runnables import RunnableLambda

from app.agents.graph import (
    AgentHandlers,
    AnalysisGraphError,
    JsonOutputRetryExhaustedError,
    build_analysis_graph,
    run_cv_analysis_graph,
)
from app.agents.schemas import (
    AnalysisGraphOutput,
    CandidateReportPayload,
    GitHubVerification,
    MatchingResult,
    OfferContext,
    ParsedCV,
)


def _sample_offer() -> OfferContext:
    return OfferContext(
        offer_id="offer-123",
        title="Backend Python Developer",
        description="Tworzenie API w FastAPI oraz praca z PostgreSQL i Dockerem.",
        required_skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        experience_level="MID",
        salary_min=14000,
        salary_max=18000,
    )


def _sample_matching() -> MatchingResult:
    return MatchingResult(
        matching_score=80,
        matched_skills=["Python", "FastAPI", "Docker"],
        missing_skills=["PostgreSQL"],
        extra_skills=["Redis"],
        experience_fit="Zgodne z poziomem MID.",
        salary_fit="W widełkach oferty.",
        matching_rationale="Mocne dopasowanie do technologii backendowych.",
    )


def _sample_report() -> CandidateReportPayload:
    return CandidateReportPayload(
        review_summary="Kandydat dobrze dopasowany do wymagań oferty.",
        strengths=["Python i FastAPI"],
        weaknesses=["Brak potwierdzenia PostgreSQL"],
        recommendation="INVITE",
    )


def test_graph_topology_contains_four_agent_nodes():
    graph = build_analysis_graph()
    drawable = graph.get_graph()
    agent_nodes = {name for name in drawable.nodes if not name.startswith("__")}

    assert agent_nodes == {"parsing", "verification", "matching", "reporting"}


def test_run_cv_analysis_graph_with_default_handlers_and_mocked_llm(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setattr(
        "app.agents.matching_agent.get_structured_model",
        lambda *_args, **_kwargs: RunnableLambda(
            lambda _msgs: {
                "experience_fit": "Doświadczenie 3 lata odpowiada poziomowi MID.",
                "salary_fit": "Brak oczekiwań finansowych w CV do porównania z widełkami.",
                "matching_rationale": "Kandydat spełnia 3 z 4 wymagań oferty.",
            }
        ),
    )
    cv_file = tmp_path / "cv_with_github.txt"
    cv_file.write_text(
        "Jan Kowalski\nGitHub: https://github.com/jankowalski-dev\nPython FastAPI Docker",
        encoding="utf-8",
    )

    output = run_cv_analysis_graph(cv_file, _sample_offer())

    assert isinstance(output, AnalysisGraphOutput)
    assert output.model_name == "qwen2.5:7b"
    assert output.parsed_cv.github_username == "jankowalski-dev"
    assert output.github_verification.status == "VERIFIED"
    assert output.github_verification.username == "jankowalski-dev"
    assert output.matching_result.matched_skills == ["Python", "FastAPI", "Docker"]
    assert output.matching_result.missing_skills == ["PostgreSQL"]
    assert 0 <= output.matching_result.matching_score <= 100
    assert "MID" in output.matching_result.experience_fit
    assert output.report_summary.recommendation in {"INVITE", "CONSIDER", "REJECT"}


@pytest.mark.parametrize(
    ("github_url", "github_username"),
    [
        (None, None),
        ("", "   "),
        ("brak", "N/A"),
        (None, "brak profilu"),
        (None, "jan--invalid"),
        ("https://github.com/", None),
        ("https://github.com/features", None),
    ],
)
def test_run_cv_analysis_graph_skips_verification_when_github_not_provided(
    tmp_path: Path,
    github_url: str | None,
    github_username: str | None,
):
    cv_file = tmp_path / "cv_no_github.txt"
    cv_file.write_text("CV bez profilu GitHub", encoding="utf-8")
    verify_calls = 0

    def verify_spy(parsed_cv: ParsedCV) -> GitHubVerification:
        nonlocal verify_calls
        verify_calls += 1
        return GitHubVerification(status="VERIFIED", username=parsed_cv.github_username)

    handlers = AgentHandlers(
        parse_cv=lambda _: ParsedCV(
            full_name="Anna Nowak",
            skills=["Python", "FastAPI"],
            github_url=github_url,
            github_username=github_username,
        ),
        verify_github=verify_spy,
        match_candidate=lambda _o, _p, _g: _sample_matching(),
        build_report=lambda _o, _p, _g, _m: _sample_report(),
    )

    output = run_cv_analysis_graph(cv_file, _sample_offer(), handlers=handlers)

    assert verify_calls == 0
    assert output.parsed_cv.github_username is None
    assert output.github_verification.status == "NOT_PROVIDED"
    assert any("Pominięto weryfikację GitHub" in warning for warning in output.warnings)


def test_graph_normalizes_github_username_from_url_and_runs_sequentially(tmp_path: Path):
    cv_file = tmp_path / "cv_url_only.txt"
    cv_file.write_text("CV z samym linkiem", encoding="utf-8")
    call_order: list[str] = []
    seen_username: list[str | None] = []

    def extract_fn(_path: Path) -> str:
        call_order.append("extract")
        return "raw cv text"

    def parse_fn(_text: str) -> ParsedCV:
        call_order.append("parse")
        return ParsedCV(
            full_name="Piotr Zieliński",
            skills=["Python"],
            github_url="https://github.com/piotr-dev?tab=repositories",
            github_username=None,
        )

    def verify_fn(parsed_cv: ParsedCV) -> GitHubVerification:
        call_order.append("verify")
        seen_username.append(parsed_cv.github_username)
        return GitHubVerification(status="VERIFIED", username=parsed_cv.github_username)

    def match_fn(
        _offer: OfferContext,
        _parsed: ParsedCV,
        _gh: GitHubVerification,
    ) -> MatchingResult:
        call_order.append("match")
        return _sample_matching()

    def report_fn(
        _offer: OfferContext,
        _parsed: ParsedCV,
        _gh: GitHubVerification,
        _match: MatchingResult,
    ) -> CandidateReportPayload:
        call_order.append("report")
        return _sample_report()

    handlers = AgentHandlers(
        extract_text=extract_fn,
        parse_cv=parse_fn,
        verify_github=verify_fn,
        match_candidate=match_fn,
        build_report=report_fn,
    )

    output = run_cv_analysis_graph(cv_file, _sample_offer(), handlers=handlers)

    assert call_order == ["extract", "parse", "verify", "match", "report"]
    assert seen_username == ["piotr-dev"]
    assert output.parsed_cv.github_username == "piotr-dev"
    assert output.github_verification.status == "VERIFIED"


def test_json_parse_errors_trigger_retry_and_collect_warnings(tmp_path: Path):
    cv_file = tmp_path / "cv_retry.txt"
    cv_file.write_text("CV tekst", encoding="utf-8")
    attempts = {"parsing": 0, "matching": 0, "reporting": 0}

    def flaky_parse(_text: str):
        attempts["parsing"] += 1
        if attempts["parsing"] == 1:
            raise json.JSONDecodeError("Expecting value", "{bad json", 1)
        return ParsedCV(full_name="Marek", skills=["Python"], github_username="marek-gh")

    def flaky_match(_offer: OfferContext, _parsed: ParsedCV, _gh: GitHubVerification):
        attempts["matching"] += 1
        if attempts["matching"] == 1:
            # Niepoprawny zakres matching_score wymusza ValidationError z Pydantic.
            return {"matching_score": 999}
        return _sample_matching()

    def flaky_report(
        _offer: OfferContext,
        _parsed: ParsedCV,
        _gh: GitHubVerification,
        _match: MatchingResult,
    ):
        attempts["reporting"] += 1
        if attempts["reporting"] == 1:
            raise OutputParserException("Invalid JSON output from LLM")
        return _sample_report()

    handlers = AgentHandlers(
        parse_cv=flaky_parse,
        verify_github=lambda p: GitHubVerification(status="VERIFIED", username=p.github_username),
        match_candidate=flaky_match,
        build_report=flaky_report,
    )

    output = run_cv_analysis_graph(
        cv_file,
        _sample_offer(),
        handlers=handlers,
        max_json_retries=2,
    )

    assert attempts == {"parsing": 2, "matching": 2, "reporting": 2}
    assert output.matching_result.matching_score == 80
    assert len(output.warnings) == 3
    assert any("parsing" in warning for warning in output.warnings)
    assert any("matching" in warning for warning in output.warnings)
    assert any("reporting" in warning for warning in output.warnings)


def test_json_retry_exhausted_raises_error_and_stops_downstream_nodes(tmp_path: Path):
    cv_file = tmp_path / "cv_bad_json.txt"
    cv_file.write_text("CV tekst", encoding="utf-8")
    parse_attempts = 0
    downstream_called = False

    def always_invalid_parse(_text: str):
        nonlocal parse_attempts
        parse_attempts += 1
        return "{not valid json"

    def should_not_run(*_args):
        nonlocal downstream_called
        downstream_called = True
        return _sample_matching()

    handlers = AgentHandlers(
        parse_cv=always_invalid_parse,
        verify_github=should_not_run,
        match_candidate=should_not_run,
        build_report=should_not_run,
    )

    with pytest.raises(JsonOutputRetryExhaustedError) as exc_info:
        run_cv_analysis_graph(
            cv_file,
            _sample_offer(),
            handlers=handlers,
            max_json_retries=2,
        )

    assert parse_attempts == 3
    assert downstream_called is False
    assert exc_info.value.node == "parsing"
    assert isinstance(exc_info.value, AnalysisGraphError)


def test_verification_exception_does_not_abort_analysis(tmp_path: Path):
    cv_file = tmp_path / "cv_gh_error.txt"
    cv_file.write_text("CV tekst", encoding="utf-8")

    def failing_verify(_parsed: ParsedCV) -> GitHubVerification:
        raise RuntimeError("GitHub rate limit 403")

    handlers = AgentHandlers(
        parse_cv=lambda _: ParsedCV(
            full_name="Katarzyna",
            skills=["Python"],
            github_username="kasia-dev",
        ),
        verify_github=failing_verify,
        match_candidate=lambda _o, _p, _g: _sample_matching(),
        build_report=lambda _o, _p, _g, _m: _sample_report(),
    )

    output = run_cv_analysis_graph(cv_file, _sample_offer(), handlers=handlers)

    assert output.github_verification.status == "API_ERROR"
    assert output.github_verification.username == "kasia-dev"
    assert output.matching_result.matching_score == 80
    assert output.report_summary.recommendation == "INVITE"
    assert any("Weryfikacja GitHub" in warning for warning in output.warnings)


def test_verification_not_found_records_warning_and_continues(tmp_path: Path):
    cv_file = tmp_path / "cv_gh_404.txt"
    cv_file.write_text("CV tekst", encoding="utf-8")

    handlers = AgentHandlers(
        parse_cv=lambda _: ParsedCV(
            full_name="Tomasz",
            skills=["Python"],
            github_username="nieistniejacy-user",
        ),
        verify_github=lambda p: GitHubVerification(
            status="NOT_FOUND",
            username=p.github_username,
            verification_note="Profil nie istnieje.",
        ),
        match_candidate=lambda _o, _p, _g: _sample_matching(),
        build_report=lambda _o, _p, _g, _m: _sample_report(),
    )

    output = run_cv_analysis_graph(cv_file, _sample_offer(), handlers=handlers)

    assert output.github_verification.status == "NOT_FOUND"
    assert any("Nie znaleziono publicznego profilu GitHub" in w for w in output.warnings)


def test_critical_node_error_is_recorded_in_state_and_short_circuits_graph(tmp_path: Path):
    cv_file = tmp_path / "cv_matching_fail.txt"
    cv_file.write_text("CV tekst", encoding="utf-8")
    report_called = False

    def failing_match(*_args):
        raise RuntimeError("Ollama connection refused")

    def report_spy(*_args):
        nonlocal report_called
        report_called = True
        return _sample_report()

    handlers = AgentHandlers(
        parse_cv=lambda _: ParsedCV(full_name="Adam", skills=["Python"]),
        match_candidate=failing_match,
        build_report=report_spy,
    )

    compiled = build_analysis_graph(handlers=handlers)
    final_state = compiled.invoke(
        {
            "file_path": cv_file,
            "offer": _sample_offer(),
            "model_name": "qwen2.5:7b",
            "warnings": [],
            "error": None,
            "failed_node": None,
            "error_kind": None,
        }
    )

    assert report_called is False
    assert final_state["failed_node"] == "matching"
    assert final_state["error"] is not None
    assert "matching" in final_state["error"]

    with pytest.raises(AnalysisGraphError) as exc_info:
        run_cv_analysis_graph(cv_file, _sample_offer(), handlers=handlers)

    assert exc_info.value.node == "matching"


def test_missing_and_empty_cv_file_fail_cleanly_in_parsing(tmp_path: Path):
    missing_file = tmp_path / "nie_istnieje.pdf"
    with pytest.raises(AnalysisGraphError) as missing_exc:
        run_cv_analysis_graph(missing_file, _sample_offer())
    assert missing_exc.value.node == "parsing"

    empty_file = tmp_path / "pusty.pdf"
    empty_file.write_bytes(b"")
    with pytest.raises(AnalysisGraphError) as empty_exc:
        run_cv_analysis_graph(empty_file, _sample_offer())
    assert empty_exc.value.node == "parsing"
    assert "pusty" in str(empty_exc.value).lower()

    whitespace_file = tmp_path / "spacje.txt"
    whitespace_file.write_text("   \n\t  ", encoding="utf-8")
    with pytest.raises(AnalysisGraphError) as ws_exc:
        run_cv_analysis_graph(whitespace_file, _sample_offer())
    assert ws_exc.value.node == "parsing"
    assert "treści tekstowej" in str(ws_exc.value).lower()


def test_graph_logs_contain_no_pii_on_success_or_failure(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
):
    pii_tokens = [
        "Janina Tajna",
        "janina.tajna@example.com",
        "+48 600 999 888",
        "janina-secret-gh",
        "Janina_Tajna_CV.txt",
        "TAJNA_TRESC_CV_12345",
    ]
    cv_file = tmp_path / "Janina_Tajna_CV.txt"
    cv_file.write_text(
        "Janina Tajna janina.tajna@example.com +48 600 999 888 "
        "https://github.com/janina-secret-gh TAJNA_TRESC_CV_12345",
        encoding="utf-8",
    )

    success_handlers = AgentHandlers(
        parse_cv=lambda _: ParsedCV(
            full_name="Janina Tajna",
            email="janina.tajna@example.com",
            phone="+48 600 999 888",
            skills=["Python"],
            github_username="janina-secret-gh",
        ),
        verify_github=lambda p: GitHubVerification(status="VERIFIED", username=p.github_username),
        match_candidate=lambda _o, _p, _g: _sample_matching(),
        build_report=lambda _o, _p, _g, _m: _sample_report(),
    )

    failing_handlers = AgentHandlers(
        parse_cv=lambda _: {
            "full_name": "Janina Tajna",
            "email": "janina.tajna@example.com",
            "experience_years": -10,  # wywołuje ValidationError z input_value zawierającym PII
        },
    )

    with caplog.at_level(logging.DEBUG, logger="app.agents.graph"):
        run_cv_analysis_graph(cv_file, _sample_offer(), handlers=success_handlers)
        with pytest.raises(JsonOutputRetryExhaustedError):
            run_cv_analysis_graph(
                cv_file,
                _sample_offer(),
                handlers=failing_handlers,
                max_json_retries=1,
            )

    for token in pii_tokens:
        assert token not in caplog.text
