import { apiFetch, apiFetchBlob } from './client';
import type {
  BatchUploadResponse,
  CandidateDetail,
  CandidateListResponse,
  CandidateQueryParams,
  LoginRequest,
  LoginResponse,
  OfferListResponse,
  OfferOut,
  OfferPayload,
  OfferProgressResponse,
  OfferStatus,
  ProgressItem,
  RecruitmentStatus,
  RegisterRequest,
  UserOut,
} from '../types/api';

export const authApi = {
  login: (payload: LoginRequest) =>
    apiFetch<LoginResponse>('/auth/login', { method: 'POST', body: JSON.stringify(payload) }, true),
  register: (payload: RegisterRequest) =>
    apiFetch<UserOut>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }, true),
  me: () => apiFetch<UserOut>('/auth/me'),
};

export const offersApi = {
  list: (status?: OfferStatus) => {
    const query = status ? `?status=${encodeURIComponent(status)}` : '';
    return apiFetch<OfferListResponse>(`/offers${query}`);
  },
  get: (offerId: string) => apiFetch<OfferOut>(`/offers/${offerId}`),
  create: (payload: OfferPayload) =>
    apiFetch<OfferOut>('/offers', { method: 'POST', body: JSON.stringify(payload) }),
  update: (offerId: string, payload: OfferPayload) =>
    apiFetch<OfferOut>(`/offers/${offerId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  remove: (offerId: string) => apiFetch<void>(`/offers/${offerId}`, { method: 'DELETE' }),
};

export const uploadsApi = {
  uploadBatch: (offerId: string, files: File[]) => {
    const formData = new FormData();
    formData.append('offer_id', offerId);
    files.forEach((file) => formData.append('files', file));
    return apiFetch<BatchUploadResponse>('/uploads', { method: 'POST', body: formData });
  },
  getOfferProgress: (offerId: string) =>
    apiFetch<OfferProgressResponse>(`/uploads/progress?offer_id=${encodeURIComponent(offerId)}`),
  getFileProgress: (fileId: string) => apiFetch<ProgressItem>(`/uploads/${fileId}/progress`),
  openPreview: async (fileId: string) => {
    const blob = await apiFetchBlob(`/uploads/${fileId}/preview`);
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank', 'noopener,noreferrer');
  },
  downloadFile: async (fileId: string, filename: string) => {
    const blob = await apiFetchBlob(`/uploads/${fileId}`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};

export const candidatesApi = {
  list: (params: CandidateQueryParams) => {
    const searchParams = new URLSearchParams({ offer_id: params.offer_id });
    if (params.status) searchParams.set('status', params.status);
    if (params.min_score !== undefined) searchParams.set('min_score', String(params.min_score));
    if (params.search) searchParams.set('search', params.search);
    if (params.sort_by) searchParams.set('sort_by', params.sort_by);
    if (params.sort_order) searchParams.set('sort_order', params.sort_order);
    if (params.limit !== undefined) searchParams.set('limit', String(params.limit));
    if (params.offset !== undefined) searchParams.set('offset', String(params.offset));
    return apiFetch<CandidateListResponse>(`/candidates?${searchParams.toString()}`);
  },
  get: (candidateId: string) => apiFetch<CandidateDetail>(`/candidates/${candidateId}`),
  updateStatus: (candidateId: string, recruitment_status: RecruitmentStatus) =>
    apiFetch<{ id: string; recruitment_status: RecruitmentStatus }>(
      `/candidates/${candidateId}/status`,
      {
        method: 'PATCH',
        body: JSON.stringify({ recruitment_status }),
      },
    ),
};
