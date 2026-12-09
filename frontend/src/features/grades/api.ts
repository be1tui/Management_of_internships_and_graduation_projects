import { apiClient } from '../../lib/api-client';
import type {
  AcademicTerm,
  ApiResponse,
  CourseEnrollment,
  CourseOffering,
  FinalGrade,
  GradeAppeal,
  GradeChangeRequest,
  GradingPolicy,
} from '../../types';

export interface EnrollmentImportResult {
  imported_count: number;
  skipped_count?: number;
  error_count: number;
  preview_token?: string | null;
  rows?: Array<{ line: number; student_code: string; full_name: string | null; class_code: string | null; errors: string[]; action: string }>;
}

export const gradesApi = {
  async getAcademicCatalog() {
    const res = await apiClient.get<ApiResponse<{ faculties: Array<{id: string; name: string}>; terms: AcademicTerm[] }>>('/academic/catalog');
    return res.data.data;
  },
  async transitionOffering(id: string, expected_status: CourseOffering['status'], status: CourseOffering['status'], reason: string) {
    const res = await apiClient.patch<ApiResponse<CourseOffering>>(`/academic/offerings/${id}/status`, { expected_status, status, reason });
    return res.data.data;
  },
  async getMyGrades() {
    const res = await apiClient.get<
      ApiResponse<{ current: FinalGrade | null; history: FinalGrade[]; appeals: GradeAppeal[] }>
    >('/grades/me');
    return res.data.data;
  },

  async listGrades(params?: { offering_id?: string; include_archived?: boolean }) {
    const res = await apiClient.get<ApiResponse<FinalGrade[]>>('/grades', { params });
    return res.data.data;
  },

  async recalculateAll(offeringId?: string) {
    const res = await apiClient.post<ApiResponse<FinalGrade[]>>(
      '/grades/recalculate',
      offeringId ? { offering_id: offeringId } : {},
    );
    return res.data.data;
  },

  async transitionGrade(id: string, action: 'approve' | 'lock' | 'publish') {
    const res = await apiClient.post<ApiResponse<FinalGrade>>(`/grades/${id}/${action}`);
    return res.data.data;
  },

  async submitAppeal(gradeId: string, payload: { grade_type: GradeAppeal['grade_type']; reason: string }) {
    const res = await apiClient.post<ApiResponse<GradeAppeal>>(`/grades/${gradeId}/appeals`, payload);
    return res.data.data;
  },

  async listAppeals(params?: { offering_id?: string; include_archived?: boolean }) {
    const res = await apiClient.get<ApiResponse<GradeAppeal[]>>('/grade-appeals', { params });
    return res.data.data;
  },

  async resolveAppeal(id: string, payload: { status: 'ACCEPTED' | 'REJECTED'; decision: string }) {
    const res = await apiClient.patch<ApiResponse<GradeAppeal>>(`/grade-appeals/${id}/resolve`, payload);
    return res.data.data;
  },

  async listChangeRequests(params?: { offering_id?: string; include_archived?: boolean }) {
    const res = await apiClient.get<ApiResponse<GradeChangeRequest[]>>('/grade-change-requests', {
      params,
    });
    return res.data.data;
  },

  async applyChangeRequest(
    id: string,
    payload?: {
      tt_score?: number;
      advisor_score?: number;
      reviewer_score?: number;
      council_score?: number;
    },
  ) {
    const res = await apiClient.post<
      ApiResponse<{ change_request: GradeChangeRequest; new_grade: FinalGrade }>
    >(`/grade-change-requests/${id}/apply`, payload);
    return res.data.data;
  },

  async getAcademicOfferings({ signal }: { signal?: AbortSignal } = {}) {
    const res = await apiClient.get<
      ApiResponse<{ terms: AcademicTerm[]; offerings: CourseOffering[]; policies: GradingPolicy[] }>
    >('/academic/offerings', { signal });
    return res.data.data;
  },

  async createOffering(payload: {
    term_id: string;
    faculty_id: string;
    name: string;
    start_at: string;
    end_at: string;
    enrollment_deadline: string;
  }) {
    const res = await apiClient.post<ApiResponse<CourseOffering>>('/academic/offerings', payload);
    return res.data.data;
  },

  async updateOffering(
    offeringId: string,
    payload: {
      name: string;
      start_at: string;
      end_at: string;
      enrollment_deadline: string;
      internship_submission_deadline?: string | null;
      thesis_submission_deadline?: string | null;
      reviewer_required: boolean;
      offer_reservation_hours: number;
      reason: string;
    },
  ) {
    const res = await apiClient.patch<ApiResponse<CourseOffering>>(
      `/academic/offerings/${offeringId}`,
      payload,
    );
    return res.data.data;
  },

  async createPolicy(
    payload: Partial<GradingPolicy> & {
      activate?: boolean;
      weight_advisor?: number | null;
      weight_reviewer?: number | null;
      weight_council?: number | null;
    },
  ) {
    const res = await apiClient.post<ApiResponse<GradingPolicy>>('/academic/policies', payload);
    return res.data.data;
  },

  async listEnrollments(params?: { offering_id?: string; page?: number; page_size?: number }) {
    const res = await apiClient.get<ApiResponse<CourseEnrollment[]>>('/academic/enrollments', {
      params,
    });
    return res.data.data;
  },

  async importEnrollmentCsv(offeringId: string, csv: string | File, mode: 'PREVIEW' | 'COMMIT', previewToken?: string) {
    const form = new FormData();
    form.append('offering_id', offeringId);
    form.append('mode', mode);
    form.append('file', csv instanceof File ? csv : new File([csv], 'official.csv', { type: 'text/csv' }));
    if (previewToken) form.append('preview_token', previewToken);
    const res = await apiClient.post<ApiResponse<EnrollmentImportResult>>('/academic/enrollments/import-file', form, { headers: { 'Content-Type': 'multipart/form-data' } });
    return res.data.data;
  },
};
