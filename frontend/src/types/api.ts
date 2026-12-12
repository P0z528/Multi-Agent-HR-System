export type OfferStatus = 'OPEN' | 'CLOSED' | 'DRAFT';
export type ExperienceLevel = 'JUNIOR' | 'MID' | 'SENIOR' | 'LEAD';
export type CvProcessingStatus = 'PENDING' | 'PROCESSING' | 'DONE' | 'FAILED';
export type RecruitmentStatus = 'NEW' | 'IN_REVIEW' | 'INVITED' | 'REJECTED';
export type GitHubStatus = 'VERIFIED' | 'NOT_PROVIDED' | 'NOT_FOUND' | 'API_ERROR';
export type RecommendationType = 'INVITE' | 'CONSIDER' | 'REJECT';

export interface UserOut {
  id: string;
  email: string;
  full_name: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: 'bearer';
  user: UserOut;
}

export interface OfferOut {
  id: string;
  title: string;
  description: string;
  required_skills: string[];
  experience_level: ExperienceLevel;
  salary_min: number | null;
  salary_max: number | null;
  status: OfferStatus;
  candidates_count: number;
  created_at: string;
  updated_at: string;
}

export interface OfferPayload {
  title: string;
  description: string;
  required_skills: string[];
  experience_level: ExperienceLevel;
  salary_min: number | null;
  salary_max: number | null;
  status: OfferStatus;
}

export interface OfferListResponse {
  items: OfferOut[];
}

export interface AcceptedUploadItem {
  file_id: string;
  offer_id: string;
  task_id: string;
  original_name: string;
  status: CvProcessingStatus;
  step: string;
}

export interface RejectedUploadItem {
  original_name: string;
  error: string;
}

export interface BatchUploadResponse {
  offer_id: string;
  accepted: AcceptedUploadItem[];
  rejected: RejectedUploadItem[];
}

export interface ProgressItem {
  file_id: string;
  offer_id: string;
  status: CvProcessingStatus;
  step: string;
  progress: number;
  error: string | null;
}

export interface OfferProgressResponse {
  offer_id: string;
  total: number;
  pending: number;
  processing: number;
  done: number;
  failed: number;
  items: ProgressItem[];
}

export interface EducationItem {
  school: string;
  degree: string | null;
  field: string | null;
  years: string | null;
}

export interface ExperienceItem {
  company: string;
  role: string;
  duration: string | null;
  highlights: string[];
}

export interface ParsedCV {
  full_name: string;
  email: string | null;
  phone: string | null;
  summary: string | null;
  skills: string[];
  experience_years: number | null;
  expected_salary: number | null;
  education: EducationItem[];
  experience: ExperienceItem[];
  github_url: string | null;
  github_username: string | null;
  other_links: string[];
}

export interface GitHubVerification {
  status: GitHubStatus;
  username: string | null;
  public_repos_count: number;
  total_stars: number;
  recent_commits_count: number;
  top_languages: string[];
  confirmed_skills: string[];
  unconfirmed_claims: string[];
  discrepancies: string[];
  verification_note: string;
}

export interface MatchingResult {
  matching_score: number;
  matched_skills: string[];
  missing_skills: string[];
  extra_skills: string[];
  experience_fit: string;
  salary_fit: string;
  matching_rationale: string;
}

export interface CandidateReportPayload {
  review_summary: string;
  strengths: string[];
  weaknesses: string[];
  recommendation: RecommendationType;
}

export interface CandidateListItem {
  id: string;
  offer_id: string;
  file_id: string;
  original_filename: string;
  full_name: string;
  email: string | null;
  github_username: string | null;
  matching_score: number;
  recruitment_status: RecruitmentStatus;
  github_verification_status: GitHubStatus;
  created_at: string;
}

export interface CandidateListResponse {
  offer_id: string;
  total: number;
  items: CandidateListItem[];
}

export interface StatusHistoryItem {
  old_status: RecruitmentStatus | null;
  new_status: RecruitmentStatus;
  changed_at: string;
}

export interface CandidateDetail {
  id: string;
  offer_id: string;
  file_id: string;
  original_filename: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  github_username: string | null;
  github_url: string | null;
  matching_score: number;
  recruitment_status: RecruitmentStatus;
  model_name: string;
  parsed_cv: ParsedCV;
  github_verification: GitHubVerification;
  matching_result: MatchingResult;
  report_summary: CandidateReportPayload;
  status_history: StatusHistoryItem[];
  created_at: string;
}

export interface CandidateQueryParams {
  offer_id: string;
  status?: RecruitmentStatus;
  min_score?: number;
  search?: string;
  sort_by?: 'matching_score' | 'created_at' | 'full_name';
  sort_order?: 'asc' | 'desc';
  limit?: number;
  offset?: number;
}
