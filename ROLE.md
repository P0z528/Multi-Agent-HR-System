# Podział ról i plan realizacji projektu: Asystent Rekrutacji i Analizy CV (Multi-Agent HR System)

Dokument określa podział odpowiedzialności dla 5-osobowego zespołu realizującego projekt **Asystent Rekrutacji i Analizy CV** w terminie **30.11.2026 - 31.01.2027**.

---

## 1. Podział ról i modułów w repozytorium

### Kacper Łazorczyk: Backend Core & Baza Danych (FastAPI + PostgreSQL)
* **Katalogi w repozytorium:** `backend/app/models/`, `backend/app/api/` (routery `auth.py`, `offers.py`, `candidates.py`), `backend/alembic/`
* **Zakres programistyczny:**
  * Projekt relacyjnej bazy danych o rozbudowanej strukturze w PostgreSQL z wykorzystaniem SQLAlchemy (rekruterzy, oferty pracy, dokumenty CV, kandydaci, raporty w kolumnach JSONB, statusy przetwarzania i historia zmian statusów rekrutacyjnych) oraz obsługa migracji (Alembic).
  * Uwierzytelnianie rekruterów w oparciu o OAuth2 / JWT, haszowanie haseł `bcrypt` oraz rejestracja lub seed kont startowych (**WN-01**).
  * Pełna obsługa operacji CRUD dla ofert pracy wraz ze statusem stanowiska (**WF-01**).
  * Endpointy REST API dla widoku kandydatów: lista z filtrowaniem i sortowaniem po wskaźniku dopasowania, zmiana statusów rekrutacyjnych, szczegóły raportu kandydata (`GET /candidates/{id}`) oraz odczyt statusu przetwarzania i ewentualnych błędów analizy (**WF-06**, **WF-07**, **WN-04**).
* **Zadania z harmonogramu (Gantt):** Etap 2 (projekt bazy i kontrakt API), Etap 4 (JWT i CRUD ofert), wsparcie Etapu 10 (API pod tabelę, szczegóły raportu i statusy), Etap 12 (testy jednostkowe endpointów).
* **Dokumentacja:** Diagram ERD, opis techniczny działania warstwy ORM oraz dokumentacja endpointów w Swagger/OpenAPI i docstrings w kodzie.

### Sebastian Kuzyk: Infra, Kolejka i Upload CV (Docker + Ollama + Celery/Redis)
* **Katalogi w repozytorium:** `docker-compose.yml`, `Dockerfiles`, `.github/`, `backend/app/api/uploads.py`, `backend/app/worker/`, `backend/app/services/storage.py`
* **Zakres programistyczny:**
  * Konfiguracja środowiska kontenerowego w Docker Compose spinającego 6 usług w odizolowanej sieci lokalnej: Frontend, Backend API, Worker Celery, PostgreSQL, Redis, Ollama (**WN-01**, **WN-02**).
  * Endpointy `multipart/form-data` do masowego wgrywania plików PDF/DOCX, przypisywania ich do konkretnych ofert pracy, bezpiecznego składowania w lokalnym systemie plików oraz pobierania/podglądu oryginalnego dokumentu CV (**WF-02**).
  * Konfiguracja kolejki asynchronicznej Celery + Redis do wsadowego przetwarzania CV w tle, raportowania postępu zadań oraz zarządzania obciążeniem lokalnego modelu LLM (**WF-09**, **WN-03**).
  * Konfiguracja CI (GitHub Actions) do automatycznego uruchamiania testów przy każdym pushu na `dev` oraz przy PR do `main`.
* **Zadania z harmonogramu (Gantt):** Etap 3 (Docker, PostgreSQL, Ollama - priorytet na start, aby odblokować zespół), Etap 5 (Upload/podgląd CV i Celery), Etap 11 (integracja całości), Etap 12 (testy integracyjne).
* **Dokumentacja i zarządzanie:** Instrukcja uruchomienia aplikacji, opis struktury i roli Redisa (broker i backend wyników Celery, cache odpowiedzi GitHub API - układ kluczy i TTL) oraz lokalnego storage'u plików, opis architektury kontenerowej, docstrings w kodzie oraz prowadzenie tablicy zadań w GitHub Projects.

### Kacper Popowicz: Ekstrakcja CV i Weryfikacja GitHub (Agent 1 + Agent 2)
* **Katalogi w repozytorium:** `backend/app/services/extractor.py`, `backend/app/services/github.py`, `backend/app/agents/parsing_agent.py`, `backend/app/agents/verification_agent.py`
* **Zakres programistyczny:**
  * Niskopoziomowy odczyt tekstu z plików PDF (`PyMuPDF`) i DOCX (`python-docx`) wraz ze wstępną walidacją, obsługą uszkodzonych plików oraz wykrywaniem skanowanych PDF bez warstwy tekstowej (czytelny błąd `ExtractionError`, bez ciężkiego OCR w MVP - **WN-04**, **WN-09**).
  * **Agent parsingowy** (LangChain + Pydantic): ekstrakcja ustrukturyzowanych danych z CV przy użyciu wspólnego modelu Ollama (dane kontaktowe, edukacja, doświadczenie, umiejętności, link do GitHuba - **WF-03**).
  * Asynchroniczny klient `httpx` do komunikacji z publicznym GitHub REST API (wyłącznie zapytania `GET` o publiczne dane - **WN-02**, **WN-09**) z cache'owaniem odpowiedzi w Redisie (TTL), co ogranicza ryzyko przekroczenia limitów API.
  * **Agent weryfikacyjny**: pobieranie statystyk (commity, języki programowania, gwiazdki) i programistyczna konfrontacja z deklaracjami w CV w czystym Pythonie (bez zbędnych wywołań LLM, zero halucynacji) oraz bezpieczna obsługa braku profilu lub przekroczenia limitów API bez przerywania analizy (**WF-04**, **WN-04**).
  * Przygotowanie testowego zbioru CV (PDF/DOCX, w tym pliki uszkodzone i CV bez linku do GitHuba), wykorzystywanego przez cały zespół do testów agentów.
* **Zadania z harmonogramu (Gantt):** Etap 2 (schemat danych wyekstrahowanych z CV + zbiór testowych CV), Etap 6 (Agent parsingowy), Etap 7 (Agent weryfikacyjny), Etap 11 (strojenie promptów ekstrakcji), Etap 12 (testy jednostkowe z mockami plików i GitHub API).
* **Dokumentacja:** Dokumentacja kodu modułów ekstrakcji/integracji (docstrings) oraz ewentualna aktualizacja diagramu przypadków użycia (Use Case).

### Mateusz Pociecha: Orkiestracja Wieloagentowa i Ocena (LangGraph + Agent 3 + Agent 4)
* **Katalogi w repozytorium:** `backend/app/agents/graph.py`, `backend/app/agents/schemas.py`, `backend/app/agents/llm.py`, `backend/app/agents/matching_agent.py`, `backend/app/agents/reporting_agent.py`
* **Zakres programistyczny:**
  * Wrapper komunikacyjny dla lokalnego serwera Ollama (`llm.py`) obsługujący **jeden wspólny model LLM dla wszystkich agentów**, konfigurowany wyłącznie przez zmienne środowiskowe w `.env` (`OLLAMA_MODEL`, `OLLAMA_BASE_URL`, `OLLAMA_NUM_CTX`) z wymuszaniem ścisłego schematu JSON (**WN-02**, **WN-05**).
  * Definicja wspólnych schematów Pydantic dla współdzielonego stanu grafu (**WN-07**, **WN-08**).
  * Budowa grafu stanów (`StateGraph`) w LangGraph łączącego sekwencyjnie wszystkie 4 agenty (bez równoległego przeciążania lokalnego LLM) z obsługą wyjątków, zapisem komunikatów błędów i mechanizmem ponawiania prób (`retry`) przy błędach parsowania JSON (**WF-08**, **WN-04**).
  * **Agent dopasowujący**: deterministyczne wyliczanie procentowego *matching score* (0-100) oraz podział kompetencji na dopasowane, brakujące i nadmiarowe w kodzie Pythona na podstawie jawnych wag (umiejętności + potwierdzenie GitHub, doświadczenie, prognozowane wynagrodzenie), a następnie generowanie przez LLM opisowego uzasadnienia bez możliwości zmiany obliczonego wyniku (**WF-05**, **WN-07**).
  * **Agent raportujący**: synteza wyników wszystkich agentów w czytelny, ustrukturyzowany raport z mocnymi i słabymi stronami kandydata, rekomendacją oraz wyraźnym rozdzieleniem danych zadeklarowanych w CV od zweryfikowanych na GitHubie (**WF-06**, **WN-07**).
* **Zadania z harmonogramu (Gantt):** Etap 2 (wspólne schematy Pydantic dla agentów), Etap 8 (Agenty dopasowujący i raportujący + graf), Etap 11 (podpięcie grafu pod Celery i strojenie LLM), Etap 12 (testy grafu z zamockowanym LLM), Etap 13 (złożenie dokumentacji i prezentacji).
* **Dokumentacja:** Opis architektury wieloagentowej i ogólnej architektury systemu, diagram sekwencji UML (przepływ analizy CV), dobór i testy lokalnych modeli w Ollamie, docstrings w kodzie agentów oraz złożenie finalnej dokumentacji i prezentacji.

### Dariusz Wais: Frontend SPA (React + TypeScript + Tailwind + TanStack Table)
* **Katalogi w repozytorium:** `frontend/`
* **Zakres programistyczny:**
  * Ekran logowania oparty o JWT (**WN-01**).
  * Formularze tworzenia, edycji i usuwania ofert pracy (**WF-01**).
  * Moduł masowego wgrywania dokumentów CV (PDF/DOCX) z przypisywaniem do oferty, wizualizacją postępu przetwarzania w tle oraz czytelnymi komunikatami o błędach analizy (**WF-02**, **WN-03**, **WN-04**).
  * Interaktywna tabela kandydatów (TanStack Table) z sortowaniem po *matching score*, filtrowaniem oraz szybką zmianą statusów rekrutacyjnych (**WF-07**, **WN-06**).
  * Widok szczegółowy raportu kandydata wyraźnie oddzielający dane zadeklarowane w CV od zweryfikowanych informacji z GitHuba oraz umożliwiający podgląd/pobranie oryginalnego pliku CV (**WF-02**, **WF-06**, **WN-07**).
* **Zadania z harmonogramu (Gantt):** Etap 2 (makiety UI + setup projektu React/TS), Etap 9 (logowanie, oferty, upload CV), Etap 10 (tabela kandydatów, raport i podgląd CV), Etap 12 (testy UI i dopracowanie UX).
* **Dokumentacja:** Prezentacja warstwy użytkowej GUI (instrukcja użytkownika ze zrzutami ekranu) oraz dokumentacja kluczowych komponentów (TSDoc).

---

## 2. Mapa prac na kolejne tygodnie

Plan jest rozpisany tygodniowo i zgodny z datami etapów z diagramu Gantta (rys. 2 w specyfikacji). Numery w nawiasach oznaczają etapy z Gantta. Zadania wykraczające poza paski Gantta (np. prototypy przed formalnym startem etapu) to praca przygotowawcza, która tworzy bufor czasowy na okres świąteczny.

### 2.1. Terminy etapów według diagramu Gantta

| Etap | Termin | Odpowiedzialni |
| :--- | :--- | :--- |
| 2. Projekt bazy, API i UI | 30.11 - 04.12 | 1, 3, 4, 5 |
| 3. Docker, PostgreSQL, Ollama | 03.12 - 10.12 | 2 |
| 4. Logowanie JWT i CRUD ofert | 08.12 - 16.12 | 1 |
| 5. Upload CV i kolejka Celery | 14.12 - 22.12 | 2 |
| 6. Agent parsingowy (PDF/DOCX) | 18.12 - 30.12 | 3 |
| 7. Agent weryfikacyjny (GitHub API) | 28.12 - 06.01 | 3 |
| 8. Agenty: dopasowujący i raportujący | 04.01 - 14.01 | 4 |
| 9. UI: logowanie, oferty, CV | 21.12 - 05.01 | 5 |
| 10. Tabela kandydatów i raport | 04.01 - 18.01 | 5 (+ API: 1) |
| 11. Integracja i strojenie LLM | 14.01 - 23.01 | 2, 3, 4 |
| 12. Testy i obsługa błędów | 21.01 - 28.01 | wszyscy |
| 13. Dokumentacja i prezentacja | 25.01 - 31.01 | 4 (koordynacja) + wszyscy |

### 2.2. Plan tygodniowy

| Tydzień | Osoba 1 (Backend) | Osoba 2 (Infra/Queue) | Osoba 3 (Agenty 1-2) | Osoba 4 (LangGraph) | Osoba 5 (Frontend) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **T1** 30.11 - 06.12 | (2) Schemat bazy (ERD v1), kontrakt REST API w OpenAPI | (3) Repozytorium, struktura katalogów, GitHub Projects, Compose: PostgreSQL + Redis + Ollama | (2) Schemat danych z CV (z Osobą 4), zbiór testowych CV | (2) Wspólne schematy Pydantic stanu grafu, wybór modeli do testów | (2) Makiety UI, setup React/TS/Tailwind |
| **T2** 07.12 - 13.12 | (4) Modele SQLAlchemy (w tym tabele CV i analiz), migracje Alembic, JWT + bcrypt | (3) Pliki `Dockerfile`, komplet 6 usług w Compose, `.env.example` | Prototyp ekstraktora PyMuPDF/python-docx z walidacją plików | Wrapper Ollama (model z `.env`), porównanie 2-3 modeli na testowych CV | Layout, routing, klient API na mockach zgodnych z kontraktem |
| **T3** 14.12 - 20.12 | (4) CRUD ofert ze statusem + testy jednostkowe | (5) Endpoint uploadu `multipart/form-data`, przypisanie do oferty, storage plików, start konfiguracji Celery | (6) Start agenta parsingowego (LangChain + Pydantic) | Szkielet `StateGraph` z zaślepkami agentów, obsługa wyjątków i `retry` | Komponenty bazowe (formularze, tabela, powiadomienia) na mockach |
| **T4** 21.12 - 27.12 *(Święta)* | Endpointy listy kandydatów: filtry, sortowanie, statusy | (5) Zadanie Celery uruchamiające analizę, status/postęp paczki CV, limit współbieżności | (6) Agent parsingowy: testy na zbiorze CV | Prompty i schemat wyniku agenta dopasowującego (tempo świąteczne) | (9) Ekran logowania i formularze ofert podpięte pod API |
| **T5** 28.12 - 03.01 *(Sylwester)* | Endpoint szczegółów raportu i statusu analizy z komunikatem błędu | CI w GitHub Actions (lint + testy przy każdym pushu na `dev`) | (6) Koniec agenta parsingowego; (7) klient `httpx` + cache w Redisie | Prompty agenta raportującego (tempo świąteczne) | (9) Upload CV z wyborem oferty i paskiem postępu |
| **T6** 04.01 - 10.01 | (10) API pod tabelę: paginacja, dopracowanie filtrów, testy | Endpoint pobierania/podglądu oryginalnego CV, wsparcie przy podpięciu grafu do workera | (7) Agent weryfikacyjny: porównanie GitHub vs CV, obsługa braku profilu i limitów | (8) Agent dopasowujący i agent raportujący w grafie | (10) Tabela kandydatów TanStack: sortowanie, filtry, zmiana statusu |
| **T7** 11.01 - 17.01 | Testy jednostkowe API, ERD + opis ORM | (11) Integracja: upload → Celery → graf → zapis raportu w bazie | (11) Strojenie promptów ekstrakcji na realnych CV | (8) Domknięcie grafu 4 agentów; (11) podpięcie grafu pod Celery | (10) Widok raportu (CV vs GitHub) i podgląd oryginalnego CV |
| **T8** 18.01 - 24.01 | (12) Testy endpointów, poprawki błędów | (11/12) Testy e2e, poprawki konfiguracji, instrukcja uruchomienia | (12) Testy jednostkowe z mockami plików i GitHub API | (11/12) Strojenie LLM, testy grafu z zamockowanym LLM | (12) Obsługa błędów w UI, poprawki UI/UX |
| **T9** 25.01 - 31.01 | (13) Dokumentacja: ERD, ORM, opis API | (13) Opis Redisa i architektury kontenerów, merge `dev` → `main` | (13) Dokumentacja modułów ekstrakcji i weryfikacji | (13) Złożenie dokumentacji, diagram sekwencji, prezentacja | (13) Instrukcja użytkownika ze zrzutami ekranu |

### 2.3. Kamienie milowe

| Data | Kamień milowy | Kryterium ukończenia |
| :--- | :--- | :--- |
| 04.12 | **M1:** Kontrakt danych | Zatwierdzone: kontrakt REST API (OpenAPI), schematy Pydantic, ERD v1, makiety UI |
| 10.12 | **M2:** Środowisko gotowe | `docker compose up` uruchamia 6 usług, Ollama odpowiada wybranym modelem |
| 22.12 | **M3:** Backend bazowy | Logowanie JWT, CRUD ofert i upload CV tworzący zadania w Celery działają przez Swagger |
| 06.01 | **M4:** Agenty 1-2 + UI bazowe | Agenty parsingowy i weryfikacyjny zwracają poprawny JSON na zbiorze testowych CV; logowanie, oferty i upload działają w UI |
| 14.01 | **M5:** Kompletny graf | Graf 4 agentów generuje raport dla pojedynczego CV uruchomionego lokalnie |
| 23.01 | **M6:** Feature freeze | Pełny przepływ w UI: upload → analiza w tle → tabela kandydatów → raport; od tej chwili tylko poprawki błędów |
| 28.01 | **M7:** Release candidate | Testy zielone w CI, brak znanych błędów krytycznych, merge `dev` → `main` |
| 31.01 | **M8:** Oddanie projektu | Aplikacja, dokumentacja i prezentacja |

### 2.4. Ścieżka krytyczna i zależności

* **Ścieżka krytyczna:** Etap 2 → 3 → 6 → 7 → 8 → 11 → 12 → 13. Opóźnienie dowolnego z tych etapów przesuwa termin oddania, bo agenty są realizowane sekwencyjnie i dopiero kompletny graf można zintegrować z kolejką.
* **Najważniejsze zależności:**
  * Wszyscy czekają na **M1** (kontrakt danych) - bez niego frontend i agenty nie mogą pracować równolegle.
  * Osoba 3 i Osoba 4 potrzebują działającej Ollamy (**M2**); do tego czasu modele można uruchamiać lokalnie poza Dockerem.
  * Integracja (Etap 11) wymaga jednocześnie kolejki Celery (Osoba 2, **M3**) i kompletnego grafu (Osoba 4, **M5**).
  * Tabela i raport w UI (Etap 10) wymagają endpointów kandydatów i raportu od Osoby 1 - muszą być gotowe przed 04.01.
* **Ryzyka harmonogramu:**
  * Etapy 6, 7 i 9 przypadają na Święta i Sylwestra - dlatego Osoba 3 zaczyna prototyp ekstraktora już w T2, a Osoba 4 przygotowuje szkielet grafu i prompty przed formalnym startem Etapu 8.
  * Słabszy sprzęt części zespołu może spowalniać Ollamę - obowiązuje jeden lekki model Q4 (patrz sekcja 4), a testy jednostkowe używają zamockowanego LLM.
  * Limity GitHub API - cache odpowiedzi w Redisie oraz mocki w testach.

---

## 3. Zasady pracy na GitHubie (Workflow)

Aby spełnić wymóg systematycznej pracy, aktywnego udziału wszystkich członków zespołu oraz profesjonalnego zarządzania cyklem życia projektu:

1. **Struktura gałęzi (tylko 2 gałęzie: `dev` i `main`):**
   * `dev` - jedyna gałąź robocza. Wszyscy pracują i pushują bezpośrednio na `dev` (nie tworzymy osobnych branchy `feat/...`).
   * `main` - wyłącznie stabilna, gotowa wersja projektu (kamienie milowe / finał na oddanie), aktualizowana przez merge `dev` → `main`. Bezpośrednie pushe na `main` są zablokowane.
   * **Ochrona przed konfliktami na `dev`:** zawsze `git pull --rebase origin dev` przed rozpoczęciem pracy i przed każdym pushem, absolutny zakaz `git push --force`, każdy edytuje wyłącznie swoje katalogi, a zmiany w plikach wspólnych (`main.py`, `requirements.txt`, `docker-compose.yml`, `.env.example`, `schemas.py`) uzgadniamy wcześniej na Discordzie.
2. **Zarządzanie zadaniami (GitHub Projects):**
   * Tablica z kolumnami: `To Do`, `In Progress`, `In Review`, `Done`.
   * Etapy 2-13 z diagramu Gantta rozbite na mniejsze *Issues* przypisane do konkretnych osób.
   * Commity na `dev` odwołują się do numeru zadania (np. `(#12)`), a po wykonaniu przenosimy Issue do `Done`.
3. **Kontrakt danych w 1. tygodniu (równoległy start, kamień milowy M1):**
   * Osoby 1, 3, 4 i 5 ustalają do 04.12 formaty JSON (kontrakt REST API, schemat danych wyekstrahowanych z CV oraz schematy Pydantic dla agentów).
   * Dzięki temu agenty są pisane i testowane na lokalnych plikach bez czekania na Celery, a frontend powstaje na zamockowanych danych bez czekania na gotowy backend.
4. **Częste commity i przegląd zmian:**
   * Małe, regularne commity na `dev` (2-3 razy w tygodniu) z jasnymi komunikatami zamiast jednego dużego commita przed terminem; przed pushem uruchamiamy lokalnie testy.
   * Wzajemny przegląd commitów na `dev` oraz wspólna akceptacja PR `dev` → `main` przed oddaniem (Backend <-> Infra, AI 1 <-> AI 2, Frontend <-> Backend).
5. **Dokumentacja kodu źródłowego (wymóg na ocenę 4.0/5.0):**
   * Każda osoba dokumentuje swoje moduły na bieżąco: docstrings w Pythonie (modele, serwisy, agenty), opisy endpointów w FastAPI (Swagger/OpenAPI) oraz komentarze TSDoc w kluczowych komponentach React/TypeScript.

---

## 4. Uwagi techniczne i redakcyjne

* **Jeden wspólny lokalny model dla Ollamy:** Wszyscy agenci korzystają z jednego modelu Q4 uruchamianego przez Ollamę. Po benchmarku 4 modeli (`qwen2.5:7b`, `llama3.1:8b`, `mistral:7b`, `qwen2.5:3b`) zatwierdzono **`qwen2.5:7b`** (4.43 GB VRAM, najlepsza jakość ekstrakcji PL/EN) z lekkim zapasem **`qwen2.5:3b`** (2.01 GB VRAM) dla słabszych maszyn. Model, adres i rozmiar kontekstu (`OLLAMA_NUM_CTX=4096`) są konfigurowane wyłącznie przez `.env`.
* **Bezpieczeństwo danych osobowych i wydajność (RODO / WN-01, WN-03):**
  * W logach backendu i workera Celery zapisujemy wyłącznie identyfikatory (`file_id`, `offer_id`), statusy i czasy wykonania - **nigdy treści CV ani danych osobowych kandydatów (PII)**.
  * Dostęp do wszystkich endpointów CV (w tym podglądu/pobierania plików) jest chroniony tokenem JWT, a usunięcie dokumentu lub oferty usuwa powiązane pliki z dysku.
  * Obciążenie lokalnego modelu kontroluje kolejka Celery (`worker_prefetch_multiplier=1`, `--concurrency=${LLM_MAX_CONCURRENCY:-1}`) oraz atomowy semafor w Redisie (`llm:active`).
* **Poprawki w dokumentacji końcowej (pod ocenę 5.0):**
  * Usunąć zduplikowane akapity na stronach 7-8 obecnej specyfikacji (sekcje 3.1/3.2 - powtórzone opisy Frontendu, Bezpieczeństwa oraz wymagań WF-01 do WF-06).
  * Zaznaczyć na diagramie Gantta zadania kluczowe (ścieżkę krytyczną z punktu 2.4) oraz kamienie milowe z punktu 2.3.
  * Uzupełnić sekcję 1 specyfikacji o krótkie wprowadzenie (dlaczego aplikacja powstała i dla kogo jest skierowana) oraz jawnie podsumować jej zalety względem rozwiązań SOTA.
  * Dołączyć opis architektury systemu (modularny backend + worker asynchroniczny w kontenerach) oraz dodatkowy diagram UML (diagram sekwencji procesu analizy CV).
