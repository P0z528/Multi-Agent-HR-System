"""Wspólne schematy Pydantic dla stanu grafu wieloagentowego i raportów kandydatów.

Modele definiują ścisły kontrakt danych wymienianych pomiędzy czterema agentami
(parsingowym, weryfikacyjnym, dopasowującym i raportującym), warstwą zapisu JSONB
w bazie PostgreSQL oraz interfejsem REST API.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class OfferContext(BaseModel):
    """Wymagania oferty pracy przekazywane na wejście grafu analizy CV."""

    offer_id: str = Field(min_length=1, description="Identyfikator oferty pracy.")
    title: str = Field(min_length=1, description="Nazwa stanowiska.")
    description: str = Field(default="", description="Opis stanowiska i zakresu obowiązków.")
    required_skills: list[str] = Field(
        default_factory=list,
        description="Lista wymaganych umiejętności i technologii.",
    )
    experience_level: str = Field(
        default="MID",
        description="Oczekiwany poziom doświadczenia (np. JUNIOR, MID, SENIOR, LEAD).",
    )
    salary_min: int | None = Field(
        default=None,
        ge=0,
        description="Dolna granica prognozowanego wynagrodzenia (PLN).",
    )
    salary_max: int | None = Field(
        default=None,
        ge=0,
        description="Górna granica prognozowanego wynagrodzenia (PLN).",
    )

    @model_validator(mode="after")
    def _validate_salary_range(self) -> OfferContext:
        """Sprawdza spójność widełek wynagrodzenia, jeśli podano obie granice."""
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max nie może być mniejsze niż salary_min.")
        return self


class EducationItem(BaseModel):
    """Pojedynczy wpis dotyczący wykształcenia kandydata z CV."""

    school: str = Field(min_length=1, description="Nazwa uczelni lub szkoły.")
    degree: str | None = Field(default=None, description="Uzyskany tytuł lub stopień.")
    field: str | None = Field(default=None, description="Kierunek studiów lub specjalizacja.")
    years: str | None = Field(default=None, description="Okres nauki (np. 2021-2025).")


class ExperienceItem(BaseModel):
    """Pojedynczy wpis z historii zatrudnienia kandydata."""

    company: str = Field(min_length=1, description="Nazwa pracodawcy lub organizacji.")
    role: str = Field(min_length=1, description="Zajmowane stanowisko.")
    duration: str | None = Field(default=None, description="Okres zatrudnienia.")
    highlights: list[str] = Field(
        default_factory=list,
        description="Najważniejsze obowiązki, projekty i osiągnięcia.",
    )


class ParsedCV(BaseModel):
    """Wynik Agenta 1 (parsingowego) - dane zadeklarowane przez kandydata w CV."""

    full_name: str = Field(default="Nieznany kandydat", description="Imię i nazwisko kandydata.")
    email: str | None = Field(default=None, description="Adres e-mail z CV.")
    phone: str | None = Field(default=None, description="Numer telefonu z CV.")
    summary: str | None = Field(default=None, description="Krótkie podsumowanie zawodowe.")
    skills: list[str] = Field(
        default_factory=list,
        description="Lista zadeklarowanych umiejętności i technologii.",
    )
    experience_years: float | None = Field(
        default=None,
        ge=0,
        description="Szacowana łączna liczba lat doświadczenia.",
    )
    expected_salary: int | None = Field(
        default=None,
        ge=0,
        description="Oczekiwane wynagrodzenie, jeśli kandydat podał je w CV.",
    )
    education: list[EducationItem] = Field(
        default_factory=list,
        description="Lista wpisów o wykształceniu.",
    )
    experience: list[ExperienceItem] = Field(
        default_factory=list,
        description="Historia zatrudnienia kandydata.",
    )
    github_url: str | None = Field(default=None, description="Link do profilu GitHub z CV.")
    github_username: str | None = Field(
        default=None,
        description="Znormalizowany login GitHub wyodrębniony z linku.",
    )
    other_links: list[str] = Field(
        default_factory=list,
        description="Pozostałe linki z CV (np. portfolio, LinkedIn).",
    )


class GitHubVerification(BaseModel):
    """Wynik Agenta 2 (weryfikacyjnego) - dane zweryfikowane na publicznym profilu GitHub."""

    status: Literal["VERIFIED", "NOT_PROVIDED", "NOT_FOUND", "API_ERROR"] = Field(
        default="NOT_PROVIDED",
        description="Status weryfikacji profilu GitHub.",
    )
    username: str | None = Field(default=None, description="Zweryfikowany login GitHub.")
    public_repos_count: int = Field(
        default=0,
        ge=0,
        description="Liczba publicznych repozytoriów.",
    )
    total_stars: int = Field(
        default=0,
        ge=0,
        description="Łączna liczba gwiazdek w publicznych repozytoriach.",
    )
    recent_commits_count: int = Field(
        default=0,
        ge=0,
        description="Liczba ostatnich commitów widocznych w publicznej aktywności.",
    )
    top_languages: list[str] = Field(
        default_factory=list,
        description="Najczęściej używane języki programowania w repozytoriach.",
    )
    confirmed_skills: list[str] = Field(
        default_factory=list,
        description="Umiejętności z CV potwierdzone aktywnością na GitHubie.",
    )
    unconfirmed_claims: list[str] = Field(
        default_factory=list,
        description="Deklaracje z CV nieznajdujące potwierdzenia w publicznych repozytoriach.",
    )
    discrepancies: list[str] = Field(
        default_factory=list,
        description="Wykryte rozbieżności pomiędzy treścią CV a profilem GitHub.",
    )
    verification_note: str = Field(
        default="",
        description="Krótkie podsumowanie lub powód braku weryfikacji.",
    )


class MatchingResult(BaseModel):
    """Wynik Agenta 3 (dopasowującego) - ocena zgodności profilu z wymaganiami oferty."""

    matching_score: int = Field(
        ge=0,
        le=100,
        description="Procentowy wskaźnik dopasowania kandydata (0-100).",
    )
    matched_skills: list[str] = Field(
        default_factory=list,
        description="Wymagane kompetencje spełniane przez kandydata.",
    )
    missing_skills: list[str] = Field(
        default_factory=list,
        description="Wymagane kompetencje, których brakuje kandydatowi.",
    )
    extra_skills: list[str] = Field(
        default_factory=list,
        description="Kompetencje nadmiarowe względem wymagań stanowiska.",
    )
    experience_fit: str = Field(
        default="",
        description="Ocena zgodności poziomu doświadczenia z ofertą.",
    )
    salary_fit: str = Field(
        default="",
        description="Ocena dopasowania względem prognozowanego wynagrodzenia oferty.",
    )
    matching_rationale: str = Field(
        default="",
        description="Uzasadnienie przyznanego wskaźnika dopasowania.",
    )


class CandidateReportPayload(BaseModel):
    """Wynik Agenta 4 (raportującego) - końcowa synteza oceny kandydata."""

    review_summary: str = Field(
        min_length=1,
        description="Krótka, kilkuzdaniowa recenzja kandydata dla rekrutera.",
    )
    strengths: list[str] = Field(
        default_factory=list,
        description="Najważniejsze mocne strony kandydata.",
    )
    weaknesses: list[str] = Field(
        default_factory=list,
        description="Słabe strony i potencjalne ryzyka rekrutacyjne.",
    )
    recommendation: Literal["INVITE", "CONSIDER", "REJECT"] = Field(
        default="CONSIDER",
        description="Rekomendacja końcowa agenta raportującego.",
    )


class AnalysisGraphOutput(BaseModel):
    """Kompletny wynik przebiegu grafu wieloagentowego przekazywany do zapisu w bazie."""

    parsed_cv: ParsedCV = Field(description="Dane wyekstrahowane z CV (Agent 1).")
    github_verification: GitHubVerification = Field(
        description="Wynik weryfikacji profilu GitHub (Agent 2).",
    )
    matching_result: MatchingResult = Field(
        description="Wynik analizy dopasowania do oferty (Agent 3).",
    )
    report_summary: CandidateReportPayload = Field(
        description="Podsumowanie i rekomendacja końcowa (Agent 4).",
    )
    model_name: str = Field(
        min_length=1,
        description="Nazwa lokalnego modelu LLM użytego podczas analizy.",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Lista niekrytycznych ostrzeżeń zebranych w trakcie analizy.",
    )
