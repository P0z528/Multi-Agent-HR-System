from __future__ import annotations

import logging
from pathlib import Path

import pytest
from langchain_core.runnables import RunnableLambda

from app.agents.parsing_agent import (
    MAX_CV_CHARS,
    normalize_parsed_cv,
    normalize_skill_name,
    run_parsing_agent,
)
from app.agents.schemas import EducationItem, ExperienceItem, ParsedCV
from app.services.extractor import extract_text_from_file

EXAMPLE_DIR = Path(__file__).resolve().parent.parent / "examplepdf"


def test_run_parsing_agent_uses_get_chat_model_with_structured_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class DummyChatModel:
        def with_structured_output(self, schema: dict[str, object], **kwargs: object):
            captured["schema"] = schema
            captured["kwargs"] = kwargs
            return RunnableLambda(
                lambda _msgs: {
                    "full_name": "Jan Kowalski",
                    "email": "JAN.KOWALSKI@EXAMPLE.COM",
                    "skills": ["python 3.12", "Fast API", "postgres", "Python"],
                    "experience_years": 6.0,
                    "expected_salary": 22000,
                    "github_url": "https://github.com/octocat/",
                    "github_username": None,
                    "other_links": [
                        "https://github.com/octocat",
                        "https://linkedin.com/in/jan-kowalski-demo",
                    ],
                }
            )

    def fake_get_chat_model(**kwargs: object) -> DummyChatModel:
        captured["chat_kwargs"] = kwargs
        return DummyChatModel()

    monkeypatch.setattr("app.agents.parsing_agent.get_chat_model", fake_get_chat_model)

    result = run_parsing_agent("Jan Kowalski\nPython FastAPI PostgreSQL\nhttps://github.com/octocat")

    assert isinstance(result, ParsedCV)
    assert captured["chat_kwargs"] == {"temperature": 0.0}
    assert captured["kwargs"] == {"method": "json_schema"}
    schema = captured["schema"]
    assert isinstance(schema, dict)
    assert {"skills", "education", "experience", "github_username"}.issubset(
        set(schema["required"])
    )
    assert result.email == "jan.kowalski@example.com"
    assert result.skills == ["Python", "FastAPI", "PostgreSQL"]
    assert result.github_username == "octocat"
    assert result.github_url == "https://github.com/octocat"
    assert result.other_links == ["https://linkedin.com/in/jan-kowalski-demo"]


@pytest.mark.parametrize(
    ("raw_url", "raw_username", "expected_username", "expected_url"),
    [
        ("https://github.com/torvalds/linux", None, "torvalds", "https://github.com/torvalds"),
        ("github.com/tiangolo", None, "tiangolo", "https://github.com/tiangolo"),
        (None, "@octocat", "octocat", "https://github.com/octocat"),
        (None, "https://github.com/gaearon/", "gaearon", "https://github.com/gaearon"),
        ("brak", "N/A", None, None),
        ("https://github.com/features", None, None, None),
        (None, "invalid--user", None, None),
    ],
)
def test_normalize_parsed_cv_github_variants(
    raw_url: str | None,
    raw_username: str | None,
    expected_username: str | None,
    expected_url: str | None,
) -> None:
    parsed = ParsedCV(
        full_name="Test User",
        github_url=raw_url,
        github_username=raw_username,
    )

    normalized = normalize_parsed_cv(parsed)

    assert normalized.github_username == expected_username
    assert normalized.github_url == expected_url


def test_normalize_parsed_cv_recovers_github_from_other_links_or_raw_text() -> None:
    from_other = normalize_parsed_cv(
        ParsedCV(
            full_name="Tomasz Zieliński",
            other_links=["https://github.com/tiangolo", "https://zielinski.example.com"],
        )
    )
    assert from_other.github_username == "tiangolo"
    assert from_other.github_url == "https://github.com/tiangolo"
    assert from_other.other_links == ["https://zielinski.example.com"]

    from_text = normalize_parsed_cv(
        ParsedCV(full_name="Natalia Piotrowska"),
        raw_text="Kontakt: natalia@example.com | GitHub: github.com/JakeWharton",
    )
    assert from_text.github_username == "JakeWharton"
    assert from_text.github_url == "https://github.com/JakeWharton"


def test_normalize_skill_name_unifies_variants() -> None:
    assert normalize_skill_name("py") == "Python"
    assert normalize_skill_name("Python 3.12,") == "Python"
    assert normalize_skill_name("postgres") == "PostgreSQL"
    assert normalize_skill_name("PostgreSQL 16") == "PostgreSQL"
    assert normalize_skill_name("fast api") == "FastAPI"
    assert normalize_skill_name("k8s") == "Kubernetes"
    assert normalize_skill_name("React.js") == "React"
    assert normalize_skill_name("Node.js") == "Node.js"
    assert normalize_skill_name("gh actions") == "GitHub Actions"
    assert normalize_skill_name("cicd") == "CI/CD"
    assert normalize_skill_name("FastAPI (podstawy)") == "FastAPI"
    assert normalize_skill_name("podstawy Docker") == "Docker"


def test_normalize_parsed_cv_splits_grouped_and_parenthesized_skills() -> None:
    parsed = normalize_parsed_cv(
        ParsedCV(
            full_name="Elena Kowalczyk",
            skills=[
                "Containers & Orchestration: Docker, Docker Compose, Kubernetes, Helm",
                "SQL (PostgreSQL)",
                "ekstrakcja PDF (PyMuPDF)",
                "Docker (podstawy)",
            ],
        )
    )

    assert parsed.skills == [
        "Docker",
        "Docker Compose",
        "Kubernetes",
        "Helm",
        "SQL",
        "PostgreSQL",
        "PyMuPDF",
    ]


def test_normalize_parsed_cv_cleans_placeholders_and_invalid_fields() -> None:
    dirty = ParsedCV(
        full_name="  brak  ",
        email="nie-ma-malpy",
        phone="  N/A ",
        summary="  - ",
        skills=["Python", "python 3", "N/A", "Docker Compose", "docker-compose"],
        experience_years=3.46,
        expected_salary=0,
        education=[
            EducationItem(school="  ", degree="Mgr"),
            EducationItem(
                school=" Politechnika Warszawska ",
                degree=" N/A ",
                field=" Informatyka ",
                years="2015-2020",
            ),
        ],
        experience=[
            ExperienceItem(company=" ", role="Dev"),
            ExperienceItem(
                company=" FinTech ",
                role=" Backend Developer ",
                duration=" 2022 - obecnie ",
                highlights=["- API w FastAPI", "- API w FastAPI", "N/A"],
            ),
        ],
        other_links=["brak", "https://linkedin.com/in/test/", "https://linkedin.com/in/test"],
    )

    cleaned = normalize_parsed_cv(dirty)

    assert cleaned.full_name == "Nieznany kandydat"
    assert cleaned.email is None
    assert cleaned.phone is None
    assert cleaned.summary is None
    assert cleaned.skills == ["Python", "Docker Compose"]
    assert cleaned.experience_years == 3.5
    assert cleaned.expected_salary is None
    assert len(cleaned.education) == 1
    assert cleaned.education[0].school == "Politechnika Warszawska"
    assert cleaned.education[0].degree is None
    assert len(cleaned.experience) == 1
    assert cleaned.experience[0].highlights == ["API w FastAPI"]
    assert cleaned.other_links == ["https://linkedin.com/in/test/"]


def test_run_parsing_agent_rejects_empty_text() -> None:
    with pytest.raises(ValueError, match="pusty"):
        run_parsing_agent("   \n\t  ")


def test_run_parsing_agent_truncates_long_text_and_logs_no_pii(
    caplog: pytest.LogCaptureFixture,
) -> None:
    captured_prompt: dict[str, str] = {}

    def fake_invoke(messages: list[object]) -> dict[str, object]:
        captured_prompt["human"] = str(getattr(messages[1], "content", ""))
        return {
            "full_name": "Jan Kowalski",
            "email": "jan.kowalski@example.com",
            "phone": "+48 501 234 567",
            "skills": ["Python"],
            "github_url": "https://github.com/octocat",
        }

    long_cv = "Jan Kowalski\njan.kowalski@example.com\n" + ("Python " * 3000)

    with caplog.at_level(logging.DEBUG, logger="app.agents.parsing_agent"):
        result = run_parsing_agent(long_cv, llm_runnable=RunnableLambda(fake_invoke))

    assert result.full_name == "Jan Kowalski"
    assert len(captured_prompt["human"]) < len(long_cv)
    assert len(captured_prompt["human"]) <= MAX_CV_CHARS + 200

    joined_logs = "\n".join(record.getMessage() for record in caplog.records)
    assert "Jan Kowalski" not in joined_logs
    assert "jan.kowalski@example.com" not in joined_logs
    assert "501 234 567" not in joined_logs
    assert "octocat" not in joined_logs
    assert "Agent 1:" in joined_logs


def test_extractor_feeds_parsing_agent_for_sample_pdf_and_docx() -> None:
    pdf_text = extract_text_from_file(EXAMPLE_DIR / "05_data_engineer_multipage_pl.pdf")
    docx_text = extract_text_from_file(EXAMPLE_DIR / "07_backend_python_pl.docx")

    parsed_pdf = run_parsing_agent(
        pdf_text,
        llm_runnable=RunnableLambda(
            lambda _msgs: {
                "full_name": "Tomasz Zieliński",
                "skills": ["Python 3.12", "LangChain", "LangGraph", "PyMuPDF"],
                "experience_years": 5.0,
            }
        ),
    )
    assert parsed_pdf.full_name == "Tomasz Zieliński"
    assert parsed_pdf.github_username == "tiangolo"
    assert parsed_pdf.skills == ["Python", "LangChain", "LangGraph", "PyMuPDF"]

    parsed_docx = run_parsing_agent(
        docx_text,
        llm_runnable=RunnableLambda(
            lambda _msgs: {
                "full_name": "Michał Lewandowski",
                "skills": ["Python", "FastAPI", "SQLAlchemy", "PostgreSQL"],
                "expected_salary": 18000,
                "github_url": "https://github.com/tiangolo",
            }
        ),
    )
    assert parsed_docx.full_name == "Michał Lewandowski"
    assert parsed_docx.expected_salary == 18000
    assert parsed_docx.github_username == "tiangolo"
