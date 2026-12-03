import axios from 'axios';
import { apiClient, extractApiErrorMessage } from '../../lib/api-client';
import type { ApiErrorPayload, ApiResponse } from '../../types';

export type JobStatus = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'PARTIAL' | 'FAILED' | 'CANCELLED';
export type ReportState = JobStatus | 'NOT_RUN' | 'STALE';
export type ReviewAction = 'STUDENT_EXPLANATION' | 'ADVISOR_COMMENT' | 'REVIEWER_COMMENT' | 'FACULTY_CONCLUSION';
export type CheckScope = 'INTERNAL' | 'EXTERNAL' | 'FULL';
export type SourceCategory = 'INTERNAL' | 'ACADEMIC' | 'INTERNET';

export interface SourceBreakdown {
  eligible_tokens: number;
  internal_tokens: number | null;
  internal_percent: number | null;
  academic_tokens: number | null;
  academic_percent: number | null;
  internet_tokens: number | null;
  internet_percent: number | null;
  external_tokens: number | null;
  external_percent: number | null;
  overall_tokens: number | null;
  overall_percent: number | null;
}

export interface Job {
  id: string;
  status: JobStatus;
  job_type: 'INDEX_DOCUMENT' | 'CHECK_SIMILARITY';
  generation: number | null;
  progress: string | null;
  error_code: string | null;
  attempts: number;
  original_name?: string | null;
  report_id?: string | null;
}

export interface Report {
  report_id: string;
  version_id: string | null;
  generation: number;
  lexical_percent: number | null;
  semantic_only_percent: number | null;
  lexical_status: JobStatus;
  freshness: 'FRESH' | 'STALE';
  redacted: boolean;
  review_state: 'REVIEWED' | 'NEEDS_REVIEW' | 'PENDING_REVIEW';
  coverage: Record<string, number>;
  warnings: string[];
  snapshot_at: string;
  revisions: { active: number; historical: number };
  eligible_sources: number | null;
  pending_sources: number | null;
  failed_sources: number | null;
  eligible_tokens: number | null;
  matched_tokens: number | null;
  semantic_only_tokens?: number | null;
  excluded_tokens: number | null;
  explanation_summary?: string | null;
  explanation_source?: 'LLM' | 'TEMPLATE';
  explanation_provider?: string | null;
  check_scope?: CheckScope;
  source_breakdown?: SourceBreakdown | null;
  report_hash?: string | null;
  disclaimer: string;
  reviews?: { id: string; actor_role: string; action_type: ReviewAction; content: string; supersedes_id: string | null }[];
}

export interface ReportBlock {
  id: string;
  text: string;
  page?: number | null;
  kind: string;
  exclusions?: { start: number; end: number; reason: string }[];
}

export interface ReportDocument {
  report_id: string;
  redacted: boolean;
  blocks: ReportBlock[];
  token_count: number;
  eligible_token_count: number;
}

export interface RecalculateFilter {
  exclude_categories?: SourceCategory[];
  exclude_match_types?: ('EXACT' | 'NEAR_EXACT' | 'SEMANTIC')[];
  min_match_tokens?: number;
  exclude_source_labels?: string[];
}

export interface RecalculatedResult {
  report_id: string;
  redacted: boolean;
  recalculated: boolean;
  eligible_tokens: number;
  lexical_percent: number | null;
  semantic_only_percent: number | null;
  matched_tokens: number;
  semantic_only_tokens: number | null;
  excluded_match_count: number;
  kept_match_count: number;
  kept_match_ids: string[];
  source_breakdown: SourceBreakdown | null;
}

export interface VersionComparison {
  target_version_id: string;
  other_version_id: string;
  target_report: Report;
  other_report: Report;
  comparable: boolean;
  warnings: string[];
  delta_lexical_percent: number | null;
  resolved_matches: Match[];
  new_matches: Match[];
  persisted_matches: Match[];
}

export interface Match {
  id: string;
  type: 'EXACT' | 'NEAR_EXACT' | 'SEMANTIC';
  alignment_score?: number;
  source_label: string;
  source_category?: SourceCategory;
  source_title?: string | null;
  source_url?: string | null;
  source_doi?: string | null;
  source_domain?: string | null;
  source_provider?: string | null;
  verification_status?: string | null;
  public_source_excerpt?: string | null;
  target_token_span: [number, number];
  target_intervals?: [number, number][];
  target_locations: [string, number, number][];
  target_excerpt: string | null;
  matched_tokens?: number;
  ai_classification?: string | null;
  ai_confidence?: string | null;
  ai_explanation?: string | null;
}

export interface VersionSummary {
  state?: string;
  latest_attempt: Job | null;
  latest_usable_report: Report | null;
  concluded_report: Report | null;
  verify_requires_review?: boolean;
}

export interface Quota {
  limit: number;
  charged: number;
  reserved: number;
  remaining: number;
}

export interface Offering {
  id: string;
  name: string;
  faculty_id: string;
  thesis_submission_deadline: string | null;
  can_manage_history: boolean;
}

export interface FacultySubmission {
  assignment_id: string;
  submission_id: string;
  submission_status: string;
  version_id: string;
  revision_no: number;
  is_current: boolean;
  student_name: string;
  student_code: string;
  topic_title: string;
  state: ReportState;
}

export interface Source {
  id: string;
  source_type: 'CORPUS_SEED' | 'SUBMISSION_VERSION';
  scope: string;
  index_status: string;
  active: boolean;
  expires_at: string;
  evidence_ref?: string | null;
  original_name?: string | null;
}

interface PoolResult {
  items: { version_id: string; job_id?: string; code?: string; retry_after?: number }[];
  has_more?: boolean;
  pending?: number;
  failed?: number;
  revision?: { active: number; historical: number };
}

const keyHeader = (key: string) => ({ 'Idempotency-Key': key });
const root = '/ai';
const versionRoot = '/thesis/submission-versions';

async function data<T>(path: string, signal?: AbortSignal, params?: Record<string, unknown>) {
  return (await apiClient.get<ApiResponse<T>>(path, { signal, params })).data.data;
}

async function pageOf<T>(path: string, page: number, signal?: AbortSignal, params?: Record<string, unknown>, pageSize = 10) {
  return (await apiClient.get<ApiResponse<T>>(path, { signal, params: { page, page_size: pageSize, ...params } })).data;
}

async function create<T>(path: string, body: unknown, key: string) {
  return (await apiClient.post<ApiResponse<T>>(path, body, { headers: keyHeader(key) })).data.data;
}

export const similarityApi = {
  quota: (id: string, page: number, signal?: AbortSignal) =>
    pageOf<{ quota: Quota; items: Job[] }>(`/thesis/assignments/${id}/similarity-prechecks`, page, signal),
  precheck: (id: string, fileId: string, key: string) =>
    create<Quota & { job_id: string }>(`/thesis/assignments/${id}/similarity-precheck`, { file_id: fileId }, key),
  version: (id: string, signal?: AbortSignal) =>
    data<VersionSummary>(`${versionRoot}/${id}/similarity-report`, signal),
  history: (id: string, page: number, signal?: AbortSignal) =>
    pageOf<Report[]>(`${versionRoot}/${id}/similarity-reports`, page, signal),
  report: (id: string, signal?: AbortSignal) => data<Report>(`${root}/similarity-reports/${id}`, signal),
  document: (id: string, signal?: AbortSignal) => data<ReportDocument>(`${root}/similarity-reports/${id}/document`, signal),
  matches: (id: string, page: number, signal?: AbortSignal, pageSize = 20) =>
    pageOf<Match[]>(`${root}/similarity-reports/${id}/matches`, page, signal, undefined, pageSize),
  recalculate: async (id: string, filter: RecalculateFilter, signal?: AbortSignal) =>
    (await apiClient.post<ApiResponse<RecalculatedResult>>(`${root}/similarity-reports/${id}/recalculate`, filter, { signal })).data.data,
  compare: (versionId: string, otherVersionId: string, signal?: AbortSignal) =>
    data<VersionComparison>(`${versionRoot}/${versionId}/compare`, signal, { other_version_id: otherVersionId }),
  review: (id: string, action: ReviewAction, text: string, key: string, supersedes?: string) =>
    create(`${root}/similarity-reports/${id}/reviews`, { action, text, supersedes_id: supersedes }, key),
  recheck: (ids: string[], reason: string, key: string, checkScope: CheckScope = 'INTERNAL') =>
    create<PoolResult>(`${root}/similarity-checks/recheck`, { version_ids: ids, reason, check_scope: checkScope }, key),
  reconcile: (offering: string, reason: string, key: string, checkScope: CheckScope = 'INTERNAL') =>
    create<PoolResult>(`${root}/similarity-checks/reconcile-offering`, { offering_id: offering, reason, check_scope: checkScope }, key),
  offerings: (page: number, signal?: AbortSignal) =>
    pageOf<Offering[]>(`${root}/faculty/offerings`, page, signal, undefined, 40),
  submissions: (offering: string, state: string, page: number, signal?: AbortSignal) =>
    pageOf<FacultySubmission[]>(`${root}/faculty/submissions`, page, signal, { offering_id: offering, state: state || undefined }),
  submissionVersions: (offering: string, assignment: string, page: number, signal?: AbortSignal) =>
    pageOf<FacultySubmission[]>(`${root}/faculty/submissions`, page, signal, { offering_id: offering, assignment_id: assignment }),
  verify: async (submission: string, decision: 'VERIFIED' | 'CHANGES_REQUESTED', reason: string, report?: Report) =>
    apiClient.patch(`/thesis/submissions/${submission}/verify`, {
      decision, reason,
      ...(report && {
        expected_version_id: report.version_id,
        expected_report_id: report.report_id,
        expected_generation: report.generation,
        expected_revisions: report.revisions,
      }),
    }),
  corpus: (faculty: string, offering: string | undefined, status: string, page: number, signal?: AbortSignal, q?: string) =>
    pageOf<Source[]>(`${root}/corpus`, page, signal, {
      faculty_id: faculty, offering_id: offering, status: status || undefined,
      scope: offering ? 'ACTIVE_WITHIN_OFFERING' : 'CORPUS_HISTORICAL',
      q: q?.trim() || undefined,
    }),
  seed: (payload: { file_id: string; offering_id?: string; faculty_id: string; evidence_ref: string; expires_at?: string }, key: string) =>
    create(`${root}/corpus/seed`, payload, key),
  revoke: (id: string, reason: string, key: string) =>
    apiClient.delete(`${root}/corpus/${id}`, { data: { reason }, headers: keyHeader(key) }),
  failed: (page: number, signal?: AbortSignal, offering?: string) =>
    pageOf<Job[]>(`${root}/jobs/failed`, page, signal, { offering_id: offering }),
  retry: (id: string, reason: string, key: string) => create(`${root}/jobs/${id}/retry`, { reason }, key),
  operations: (signal?: AbortSignal) =>
    data<{ enabled: boolean; active_workers: number; queue: Partial<Record<JobStatus, number>> }>(`${root}/operations/status`, signal),
  stats: (offering: string, signal?: AbortSignal) =>
    data<{ suppressed: boolean; count?: number; average_lexical_percent?: number }>(`${root}/statistics`, signal, { offering_id: offering }),
  panelSummary: (schedule: string, signal?: AbortSignal) =>
    data<{ state?: string; version_id?: string; lexical_percent?: number | null; lexical_status?: JobStatus; freshness?: 'FRESH' | 'STALE' }>(
      `${root}/panel-bindings/${schedule}/summary`, signal,
    ),
  bind: (schedule: string, version: string) => apiClient.put(`${root}/panel-bindings/${schedule}`, { version_id: version }),
  export: async (id: string, format: 'pdf' | 'csv', signal?: AbortSignal) =>
    (await apiClient.get<Blob>(`${root}/similarity-reports/${id}/export`, {
      responseType: 'blob', params: { format }, signal,
    })).data,
};

export function errorCode(error: unknown) {
  if (axios.isAxiosError<ApiErrorPayload>(error)) return error.response?.data?.error?.code;
}

const messages: Record<string, string> = {
  NOT_ENABLED: 'Kiểm tra tương đồng đang tắt.',
  POLICY_BLOCKED: 'Phiên bản hoặc tệp chưa được phép đưa vào kiểm tra.',
  PRECHECK_CLOSED: 'Đã ngoài thời gian kiểm tra nháp hoặc phân công không còn hiệu lực.',
  QUOTA_EXHAUSTED: 'Đã hết lượt kiểm tra nháp.',
  RECHECK_COOLDOWN: 'Phiên bản vừa được yêu cầu kiểm lại. Vui lòng chờ đủ 5 phút.',
  INDEX_PENDING: 'Kho đang có nguồn chờ lập chỉ mục. Hãy thử đối soát lại sau.',
  RECONCILE_TOO_EARLY: 'Chỉ đối soát sau khi hết hạn nộp của đợt học phần.',
  RETRY_NOT_ALLOWED: 'Tác vụ này không đủ điều kiện thử xử lý lại.',
  FORBIDDEN: 'Vai trò hiện tại không được phép thực hiện thao tác này.',
  NOT_FOUND: 'Đối tượng không còn trong phạm vi được cấp.',
  QUEUE_LIMIT: 'Hàng đợi đang đầy. Vui lòng thử lại sau.',
  AI_REVIEW_REQUIRED: 'Cần báo cáo đầy đủ, còn hiệu lực và kết luận của Khoa.',
  AI_VERSION_MISMATCH: 'Phiên bản hoặc báo cáo đã thay đổi. Hãy tải lại trước khi xác minh.',
  NO_EXTRACTABLE_TEXT: 'Tài liệu chưa có văn bản trích xuất được.',
  NO_ELIGIBLE_TEXT: 'Không còn văn bản đủ điều kiện đối chiếu.',
  INSUFFICIENT_CORPUS: 'Kho chưa đủ nguồn đã lập chỉ mục.',
  SOURCE_RESTRICTED: 'Bằng chứng đã được ẩn theo quyền xử lý dữ liệu.',
  INCOMPLETE_CORPUS: 'Kho còn nguồn đang chờ hoặc lập chỉ mục lỗi.',
  CANDIDATE_BUDGET: 'Hệ thống mới kiểm tra được một phần các nguồn ứng viên.',
  PARTIAL_EXTRACTION: 'Chỉ một phần văn bản trích xuất được.',
  SNAPSHOT_STALE: 'Kho thay đổi trong lúc đối chiếu. Hãy kiểm tra lại.',
  IDEMPOTENCY_CONFLICT: 'Yêu cầu cũ có nội dung khác. Hãy gửi yêu cầu mới.',
  FILE_NOT_READY: 'Tệp chưa sẵn sàng hoặc chưa quét xong.',
  STORAGE_UNAVAILABLE: 'Kho tệp tạm thời chưa sẵn sàng.',
  DEPENDENCY_FAILED: 'Không thể lập chỉ mục nguồn cần cho lần kiểm tra.',
  DEPENDENCY_TIMEOUT: 'Quá thời hạn chờ lập chỉ mục.',
  COMPARISON_UNAVAILABLE: 'Chưa đủ báo cáo hoàn chỉnh để so sánh hai phiên bản.',
  DIFFERENT_ASSIGNMENT: 'Chỉ được so sánh các phiên bản trong cùng một đồ án.',
  CHECK_SCOPE_MISMATCH: 'Hai phiên bản dùng phạm vi kiểm tra khác nhau nên chênh lệch % chỉ mang tính tham khảo.',
  CORPUS_REVISION_CHANGED: 'Kho đối chiếu đã thay đổi giữa hai lần kiểm tra.',
  CONFIG_CHANGED: 'Cấu hình thuật toán hoặc ngưỡng kiểm tra đã thay đổi giữa hai phiên bản.',
};

export function similarityMessage(code?: string, fallback = 'Yêu cầu chưa hoàn tất. Hãy thử lại.') {
  if (!code) return fallback;
  if (messages[code]) return messages[code];
  if (code.startsWith('PAGE_')) return 'Một trang PDF cần kiểm tra thủ công.';
  if (code.startsWith('UNSUPPORTED_')) return 'Một thành phần tài liệu chưa được trích xuất.';
  return fallback;
}

export function similarityError(error: unknown) {
  return similarityMessage(errorCode(error), extractApiErrorMessage(error, 'Không thể kết nối API kiểm tra tương đồng.'));
}
