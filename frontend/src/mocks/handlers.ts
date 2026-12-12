import { http, HttpResponse, delay } from 'msw';
import type {
  CandidateDetail,
  CandidateListItem,
  LoginRequest,
  OfferOut,
  OfferPayload,
  ProgressItem,
  RecruitmentStatus,
} from '../types/api';

const API_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

const mockUser = {
  id: 'u1000000000000000000000000000001',
  email: 'admin@hr.local',
  full_name: 'Anna Nowak (Rekruter)',
};

let offers: OfferOut[] = [
  {
    id: 'off00000000000000000000000000001',
    title: 'Mid Python Backend Developer',
    description: 'Rozwój mikroserwisów FastAPI, integracja z bazami PostgreSQL oraz systemami AI.',
    required_skills: ['Python', 'FastAPI', 'PostgreSQL', 'Docker', 'Redis'],
    experience_level: 'MID',
    salary_min: 13000,
    salary_max: 18000,
    status: 'OPEN',
    candidates_count: 2,
    created_at: '2026-12-08T10:00:00Z',
    updated_at: '2026-12-10T14:30:00Z',
  },
  {
    id: 'off00000000000000000000000000002',
    title: 'Senior Frontend Developer (React + TS)',
    description: 'Budowa nowoczesnych aplikacji SPA w React 19, TypeScript oraz Tailwind CSS.',
    required_skills: ['React', 'TypeScript', 'Tailwind CSS', 'Vite'],
    experience_level: 'SENIOR',
    salary_min: 18000,
    salary_max: 24000,
    status: 'OPEN',
    candidates_count: 1,
    created_at: '2026-12-09T09:15:00Z',
    updated_at: '2026-12-11T11:00:00Z',
  },
];

const candidateDetailsMap: Record<string, CandidateDetail> = {
  cand0000000000000000000000000001: {
    id: 'cand0000000000000000000000000001',
    offer_id: 'off00000000000000000000000000001',
    file_id: 'file0000000000000000000000000001',
    original_filename: 'jan_kowalski_cv.pdf',
    full_name: 'Jan Kowalski',
    email: 'jan.kowalski@example.com',
    phone: '+48 501 234 567',
    github_username: 'jankowalski-dev',
    github_url: 'https://github.com/jankowalski-dev',
    matching_score: 86,
    recruitment_status: 'NEW',
    model_name: 'qwen2.5:7b',
    parsed_cv: {
      full_name: 'Jan Kowalski',
      email: 'jan.kowalski@example.com',
      phone: '+48 501 234 567',
      summary: 'Backend Developer z 4-letnim doświadczeniem w budowie REST API i systemów rozproszonych.',
      skills: ['Python', 'FastAPI', 'PostgreSQL', 'Docker', 'Kubernetes', 'GraphQL'],
      experience_years: 4.0,
      expected_salary: 16000,
      education: [
        {
          school: 'Politechnika Rzeszowska',
          degree: 'Inżynier',
          field: 'Informatyka',
          years: '2018 - 2022',
        },
      ],
      experience: [
        {
          company: 'TechSoft Sp. z o.o.',
          role: 'Python Developer',
          duration: '2022 - obecnie',
          highlights: [
            'Projektowanie i wdrażanie API w FastAPI obsługujących 500 req/s',
            'Optymalizacja zapytań SQL w PostgreSQL oraz konteneryzacja w Dockerze',
          ],
        },
      ],
      github_url: 'https://github.com/jankowalski-dev',
      github_username: 'jankowalski-dev',
      other_links: ['https://linkedin.com/in/jankowalski-dev'],
    },
    github_verification: {
      status: 'VERIFIED',
      username: 'jankowalski-dev',
      public_repos_count: 18,
      total_stars: 47,
      recent_commits_count: 64,
      top_languages: ['Python', 'Dockerfile', 'TypeScript'],
      confirmed_skills: ['Python', 'FastAPI', 'Docker'],
      unconfirmed_claims: ['Kubernetes', 'GraphQL'],
      discrepancies: ['Brak publicznych repozytoriów potwierdzających komercyjny Kubernetes.'],
      verification_note: 'Aktywny profil z regularnymi commitami w projektach Python/FastAPI.',
    },
    matching_result: {
      matching_score: 86,
      matched_skills: ['Python', 'FastAPI', 'PostgreSQL', 'Docker'],
      missing_skills: ['Redis'],
      extra_skills: ['Kubernetes', 'GraphQL'],
      experience_fit: '4 lata doświadczenia idealnie odpowiadają poziomowi MID.',
      salary_fit: 'Oczekiwania 16 000 PLN mieszczą się w widełkach 13 000 - 18 000 PLN.',
      matching_rationale: 'Wysokie dopasowanie kompetencji backendowych potwierdzone aktywnością na GitHubie.',
    },
    report_summary: {
      review_summary: 'Silny kandydat na stanowisko Mid Python Backend Developer z potwierdzoną praktyką.',
      strengths: [
        '4 z 5 wymaganych technologii w pełni opanowane i potwierdzone',
        'Aktywny profil GitHub (18 repozytoriów, 64 ostatnie commity)',
        'Oczekiwania finansowe w środku budżetu',
      ],
      weaknesses: ['Brak doświadczenia z Redisem w CV oraz brak potwierdzenia Kubernetesa na GitHubie'],
      recommendation: 'INVITE',
    },
    status_history: [
      { old_status: null, new_status: 'NEW', changed_at: '2026-12-10T15:00:00Z' },
    ],
    created_at: '2026-12-10T15:00:00Z',
  },
  cand0000000000000000000000000002: {
    id: 'cand0000000000000000000000000002',
    offer_id: 'off00000000000000000000000000001',
    file_id: 'file0000000000000000000000000002',
    original_filename: 'piotr_zielinski_cv.docx',
    full_name: 'Piotr Zieliński',
    email: 'p.zielinski@example.com',
    phone: '+48 602 987 654',
    github_username: null,
    github_url: null,
    matching_score: 64,
    recruitment_status: 'IN_REVIEW',
    model_name: 'qwen2.5:7b',
    parsed_cv: {
      full_name: 'Piotr Zieliński',
      email: 'p.zielinski@example.com',
      phone: '+48 602 987 654',
      summary: 'Programista Python rozwijający narzędzia automatyzacji i skrypty ETL.',
      skills: ['Python', 'PostgreSQL', 'Linux', 'Pandas'],
      experience_years: 2.5,
      expected_salary: 14000,
      education: [
        {
          school: 'AGH Kraków',
          degree: 'Magister',
          field: 'Informatyka Stosowana',
          years: '2019 - 2024',
        },
      ],
      experience: [
        {
          company: 'DataFlow S.A.',
          role: 'Junior/Mid Python Engineer',
          duration: '2024 - obecnie',
          highlights: ['Tworzenie potoków przetwarzania danych w Pythonie i PostgreSQL'],
        },
      ],
      github_url: null,
      github_username: null,
      other_links: [],
    },
    github_verification: {
      status: 'NOT_PROVIDED',
      username: null,
      public_repos_count: 0,
      total_stars: 0,
      recent_commits_count: 0,
      top_languages: [],
      confirmed_skills: [],
      unconfirmed_claims: ['Python', 'PostgreSQL'],
      discrepancies: [],
      verification_note: 'Kandydat nie podał linku do profilu GitHub w CV.',
    },
    matching_result: {
      matching_score: 64,
      matched_skills: ['Python', 'PostgreSQL'],
      missing_skills: ['FastAPI', 'Docker', 'Redis'],
      extra_skills: ['Linux', 'Pandas'],
      experience_fit: '2.5 roku doświadczenia — dolna granica dla roli MID.',
      salary_fit: 'Oczekiwania 14 000 PLN w dolnej części widełek.',
      matching_rationale: 'Dobre podstawy Python/SQL, ale braki w stacku webowym (FastAPI) i konteneryzacji.',
    },
    report_summary: {
      review_summary: 'Kandydat z potencjałem w obszarze danych, wymaga wdrożenia w FastAPI oraz Docker.',
      strengths: ['Solidna znajomość Pythona i baz PostgreSQL', 'Rozsądne oczekiwania finansowe'],
      weaknesses: ['Brak profilu GitHub do weryfikacji kodu', 'Brak komercyjnego FastAPI i Dockera'],
      recommendation: 'CONSIDER',
    },
    status_history: [
      { old_status: null, new_status: 'NEW', changed_at: '2026-12-11T09:00:00Z' },
      { old_status: 'NEW', new_status: 'IN_REVIEW', changed_at: '2026-12-11T12:20:00Z' },
    ],
    created_at: '2026-12-11T09:00:00Z',
  },
};

const uploadPollCounter: Record<string, number> = {};
const uploadedItemsByOffer: Record<string, ProgressItem[]> = {};

export const handlers = [
  http.post(`${API_URL}/auth/login`, async ({ request }) => {
    await delay(250);
    const body = (await request.json()) as LoginRequest;
    if (!body.email || !body.password) {
      return HttpResponse.json({ detail: 'Nieprawidłowy e-mail lub hasło.' }, { status: 401 });
    }
    return HttpResponse.json({
      access_token: 'mock-jwt-token-dev-2026',
      token_type: 'bearer',
      user: { ...mockUser, email: body.email },
    });
  }),

  http.post(`${API_URL}/auth/register`, async ({ request }) => {
    await delay(250);
    const body = (await request.json()) as { email: string; full_name: string };
    return HttpResponse.json(
      { id: crypto.randomUUID().replace(/-/g, ''), email: body.email, full_name: body.full_name },
      { status: 201 },
    );
  }),

  http.get(`${API_URL}/auth/me`, async () => {
    await delay(100);
    return HttpResponse.json(mockUser);
  }),

  http.get(`${API_URL}/offers`, async ({ request }) => {
    await delay(200);
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const items = status ? offers.filter((o) => o.status === status) : offers;
    return HttpResponse.json({ items });
  }),

  http.get(`${API_URL}/offers/:offerId`, async ({ params }) => {
    await delay(150);
    const offer = offers.find((o) => o.id === params.offerId);
    if (!offer) {
      return HttpResponse.json({ detail: 'Nie znaleziono oferty.' }, { status: 404 });
    }
    return HttpResponse.json(offer);
  }),

  http.post(`${API_URL}/offers`, async ({ request }) => {
    await delay(250);
    const payload = (await request.json()) as OfferPayload;
    const now = new Date().toISOString();
    const created: OfferOut = {
      id: crypto.randomUUID().replace(/-/g, ''),
      ...payload,
      candidates_count: 0,
      created_at: now,
      updated_at: now,
    };
    offers = [created, ...offers];
    return HttpResponse.json(created, { status: 201 });
  }),

  http.put(`${API_URL}/offers/:offerId`, async ({ params, request }) => {
    await delay(250);
    const payload = (await request.json()) as OfferPayload;
    const idx = offers.findIndex((o) => o.id === params.offerId);
    if (idx === -1) {
      return HttpResponse.json({ detail: 'Nie znaleziono oferty.' }, { status: 404 });
    }
    offers[idx] = { ...offers[idx], ...payload, updated_at: new Date().toISOString() };
    return HttpResponse.json(offers[idx]);
  }),

  http.delete(`${API_URL}/offers/:offerId`, async ({ params }) => {
    await delay(200);
    const exists = offers.some((o) => o.id === params.offerId);
    if (!exists) {
      return HttpResponse.json({ detail: 'Nie znaleziono oferty.' }, { status: 404 });
    }
    offers = offers.filter((o) => o.id !== params.offerId);
    return new HttpResponse(null, { status: 204 });
  }),

  http.post(`${API_URL}/uploads`, async ({ request }) => {
    await delay(300);
    const formData = await request.formData();
    const offerId = String(formData.get('offer_id') || '');
    const files = formData.getAll('files') as File[];

    const accepted = [];
    const rejected = [];

    for (const file of files) {
      const lower = file.name.toLowerCase();
      if (!lower.endsWith('.pdf') && !lower.endsWith('.docx')) {
        rejected.push({
          original_name: file.name,
          error: 'Dozwolone są tylko pliki PDF i DOCX.',
        });
        continue;
      }
      const fileId = crypto.randomUUID().replace(/-/g, '');
      uploadPollCounter[fileId] = 0;

      const progressItem: ProgressItem = {
        file_id: fileId,
        offer_id: offerId,
        status: 'PENDING',
        step: 'queued',
        progress: 10,
        error: null,
      };
      uploadedItemsByOffer[offerId] = [...(uploadedItemsByOffer[offerId] || []), progressItem];

      accepted.push({
        file_id: fileId,
        offer_id: offerId,
        task_id: crypto.randomUUID(),
        original_name: file.name,
        status: 'PENDING',
        step: 'queued',
      });
    }

    return HttpResponse.json({ offer_id: offerId, accepted, rejected });
  }),

  http.get(`${API_URL}/uploads/progress`, async ({ request }) => {
    await delay(150);
    const url = new URL(request.url);
    const offerId = url.searchParams.get('offer_id') || '';
    const items: ProgressItem[] = (uploadedItemsByOffer[offerId] || []).map((item) => {
      const count = (uploadPollCounter[item.file_id] = (uploadPollCounter[item.file_id] || 0) + 1);
      if (count === 1) return { ...item, status: 'PROCESSING' as const, step: 'parsing_cv', progress: 35 };
      if (count === 2) return { ...item, status: 'PROCESSING' as const, step: 'verifying_github', progress: 70 };
      return { ...item, status: 'DONE' as const, step: 'completed', progress: 100 };
    });
    uploadedItemsByOffer[offerId] = items;

    return HttpResponse.json({
      offer_id: offerId,
      total: items.length,
      pending: items.filter((i) => i.status === 'PENDING').length,
      processing: items.filter((i) => i.status === 'PROCESSING').length,
      done: items.filter((i) => i.status === 'DONE').length,
      failed: items.filter((i) => i.status === 'FAILED').length,
      items,
    });
  }),

  http.get(`${API_URL}/uploads/:fileId/preview`, async () => {
    const content = new Blob(['Podgląd przykładowego pliku CV.'], {
      type: 'application/pdf',
    });
    return new HttpResponse(content, {
      status: 200,
      headers: { 'Content-Type': 'application/pdf' },
    });
  }),

  http.get(`${API_URL}/uploads/:fileId`, async () => {
    const content = new Blob(['Pobrany plik CV.'], {
      type: 'application/pdf',
    });
    return new HttpResponse(content, {
      status: 200,
      headers: { 'Content-Type': 'application/pdf' },
    });
  }),

  http.get(`${API_URL}/candidates`, async ({ request }) => {
    await delay(200);
    const url = new URL(request.url);
    const offerId = url.searchParams.get('offer_id') || '';
    const status = url.searchParams.get('status');
    const minScore = Number(url.searchParams.get('min_score') || 0);
    const search = (url.searchParams.get('search') || '').toLowerCase();
    const sortBy = url.searchParams.get('sort_by') || 'matching_score';
    const sortOrder = url.searchParams.get('sort_order') || 'desc';

    let list: CandidateListItem[] = Object.values(candidateDetailsMap)
      .filter((c) => c.offer_id === offerId)
      .map((c) => ({
        id: c.id,
        offer_id: c.offer_id,
        file_id: c.file_id,
        original_filename: c.original_filename,
        full_name: c.full_name,
        email: c.email,
        github_username: c.github_username,
        matching_score: c.matching_score,
        recruitment_status: c.recruitment_status,
        github_verification_status: c.github_verification.status,
        created_at: c.created_at,
      }));

    if (status) list = list.filter((c) => c.recruitment_status === status);
    if (minScore > 0) list = list.filter((c) => c.matching_score >= minScore);
    if (search) {
      list = list.filter(
        (c) =>
          c.full_name.toLowerCase().includes(search) ||
          (c.email && c.email.toLowerCase().includes(search)),
      );
    }

    list.sort((a, b) => {
      const dir = sortOrder === 'asc' ? 1 : -1;
      if (sortBy === 'full_name') return a.full_name.localeCompare(b.full_name) * dir;
      if (sortBy === 'created_at') return a.created_at.localeCompare(b.created_at) * dir;
      return (a.matching_score - b.matching_score) * dir;
    });

    return HttpResponse.json({ offer_id: offerId, total: list.length, items: list });
  }),

  http.get(`${API_URL}/candidates/:candidateId`, async ({ params }) => {
    await delay(200);
    const candidate = candidateDetailsMap[String(params.candidateId)];
    if (!candidate) {
      return HttpResponse.json({ detail: 'Nie znaleziono kandydata.' }, { status: 404 });
    }
    return HttpResponse.json(candidate);
  }),

  http.patch(`${API_URL}/candidates/:candidateId/status`, async ({ params, request }) => {
    await delay(150);
    const candidate = candidateDetailsMap[String(params.candidateId)];
    if (!candidate) {
      return HttpResponse.json({ detail: 'Nie znaleziono kandydata.' }, { status: 404 });
    }
    const body = (await request.json()) as { recruitment_status: RecruitmentStatus };
    const oldStatus = candidate.recruitment_status;
    candidate.recruitment_status = body.recruitment_status;
    candidate.status_history.push({
      old_status: oldStatus,
      new_status: body.recruitment_status,
      changed_at: new Date().toISOString(),
    });
    return HttpResponse.json({ id: candidate.id, recruitment_status: candidate.recruitment_status });
  }),
];
