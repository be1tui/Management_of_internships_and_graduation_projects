import { apiClient } from '../../lib/api-client';
import { toRubricPayload } from '../../components/forms/RubricForm';
import type { InternshipGradeDecision, InternshipGradePolicy } from './grade-types';
import type { FinalInternshipInput } from './submission-types';
import type { ExternalEnrollment, ExternalRequestInput, ExternalDecision } from './external-types';
import type {
  ApiResponse,
  ApplicationStatus,
  CompanyEvaluation,
  EnterprisePartnership,
  ExternalCompanyRequest,
  InternshipApplication,
  InternshipPlacement,
  InternshipPosting,
  InternshipSubmission,
  ListQueryParams,
  StudentCV,
} from '../../types';

export interface EnrichedPlacement extends InternshipPlacement {
  offering_status?: string;
  grading_policy?: InternshipGradePolicy | null;
  submission: InternshipSubmission | null;
  company_evaluation: CompanyEvaluation | null;
  internship_grade: { id: string; score: number | null; status: string } | null;
}

export const internshipsApi = {
  async approveInternshipGrade(id: string, payload: { score: string; reason: string; expected_revision: string; expected_policy_revision: string }) {
    return (await apiClient.post<ApiResponse<InternshipGradeDecision>>(`/internship-placements/${id}/grade`, payload, { timeout: 60_000 })).data.data;
  },
  async internshipGradeHistory(id: string, page: number) {
    return (await apiClient.get<ApiResponse<InternshipGradeDecision[]>>(`/internship-placements/${id}/grades`, { params: { page, page_size: 10 } })).data;
  },
  async placementPage(
    scope: 'student' | 'faculty',
    params: { page: number; page_size: number; search?: string; offering_id?: string; include_archived?: boolean },
  ) {
    return (await apiClient.get<ApiResponse<EnrichedPlacement[]>>('/internship-placements', { params: { scope, ...params } })).data;
  },
  async submissionHistory(id: string, scope: 'student' | 'faculty', page: number) {
    return (await apiClient.get<ApiResponse<InternshipSubmission[]>>(`/internship-placements/${id}/submissions`, { params: { scope, page, page_size: 10 } })).data;
  },
  async listPostings(params?: ListQueryParams & { scope?: 'student' | 'enterprise' | 'faculty'; work_mode?: string }) {
    const res = await apiClient.get<ApiResponse<InternshipPosting[]>>('/internship-postings', {
      params,
    });
    return res.data;
  },

  async createPosting(payload: Partial<InternshipPosting>) {
    const res = await apiClient.post<ApiResponse<InternshipPosting>>('/internship-postings', payload);
    return res.data.data;
  },

  async submitPosting(id: string) {
    const res = await apiClient.post<ApiResponse<InternshipPosting>>(
      `/internship-postings/${id}/submit`,
    );
    return res.data.data;
  },

  async moderatePosting(id: string, payload: { decision: 'APPROVE' | 'REJECT'; reason?: string }) {
    const res = await apiClient.patch<ApiResponse<InternshipPosting>>(
      `/internship-postings/${id}/moderate`,
      payload,
    );
    return res.data.data;
  },

  async applyToPosting(
    postingId: string,
    payload: { cv_id: string; cover_letter?: string; consent_accepted: boolean },
  ) {
    const res = await apiClient.post<ApiResponse<InternshipApplication>>(
      `/internship-postings/${postingId}/apply`,
      payload,
    );
    return res.data.data;
  },

  async listCVs() {
    const res = await apiClient.get<ApiResponse<StudentCV[]>>('/student-cvs');
    return res.data.data;
  },

  async uploadCV(payload: {
    file_id: string;
  }) {
    const res = await apiClient.post<ApiResponse<StudentCV>>('/student-cvs', payload);
    return res.data.data;
  },

  async setDefaultCV(cvId: string) {
    await apiClient.patch(`/student-cvs/${cvId}/default`);
  },

  async listApplications(params?: {
    scope?: 'student' | 'enterprise' | 'faculty';
    status?: string;
    page?: number;
    page_size?: number;
  }) {
    const res = await apiClient.get<ApiResponse<InternshipApplication[]>>(
      '/internship-applications',
      { params },
    );
    return res.data.data;
  },

  async facultyConfirmApplication(
    id: string,
    payload?: { reason?: string; expected_row_version?: number },
  ) {
    const res = await apiClient.post<ApiResponse<InternshipApplication>>(
      `/internship-applications/${id}/faculty-confirm`,
      payload ?? {},
    );
    return res.data.data;
  },

  async decideApplication(id: string, payload: { status: ApplicationStatus; note?: string }) {
    const res = await apiClient.patch<ApiResponse<InternshipApplication>>(
      `/internship-applications/${id}/decision`,
      payload,
    );
    return res.data.data;
  },

  async confirmOffer(id: string, decision: 'CONFIRM' | 'DECLINE') {
    const res = await apiClient.post<ApiResponse<InternshipApplication>>(
      `/internship-applications/${id}/confirm`,
      { decision },
    );
    return res.data.data;
  },

  async listExternalRequests(scope: 'student' | 'faculty', params?: { page: number; page_size: number; search?: string }) {
    const res = await apiClient.get<ApiResponse<ExternalCompanyRequest[]>>(
      '/external-company-requests',
      { params: { scope, ...params } },
    );
    return res.data;
  },

  async externalEnrollments() {
    return (await apiClient.get<ApiResponse<ExternalEnrollment[]>>('/external-company-requests/enrollments')).data.data;
  },

  async createExternalRequest(payload: ExternalRequestInput) {
    const res = await apiClient.post<ApiResponse<ExternalCompanyRequest>>(
      '/external-company-requests',
      payload,
    );
    return res.data.data;
  },

  async reviewExternalRequest(
    id: string,
    payload: { decision: ExternalDecision; reason: string; expected_revision: string },
  ) {
    const res = await apiClient.patch<ApiResponse<ExternalCompanyRequest>>(
      `/external-company-requests/${id}/review`,
      payload,
    );
    return res.data.data;
  },

  async listPlacements(scope?: 'student' | 'enterprise' | 'faculty') {
    const res = await apiClient.get<ApiResponse<EnrichedPlacement[]>>('/internship-placements', {
      params: { scope },
    });
    return res.data.data;
  },

  async submitFinalInternship(
    placementId: string,
    payload: FinalInternshipInput,
  ) {
    const res = await apiClient.post<ApiResponse<InternshipSubmission>>(
      `/internship-placements/${placementId}/final-submission`,
      payload,
    );
    return res.data.data;
  },

  async submitCompanyEvaluation(
    placementId: string,
    payload: {
      score: number;
      evaluator_notes: string;
      signed_file_id?: string;
      signed_file_name?: string;
      rubric_items?: import('../../types').RubricCriterionItem[];
      rubric_json?: Record<string, unknown>;
      outstanding_achievements?: string;
      limitations?: string;
    },
  ) {
    const body = {
      ...payload,
      rubric_items: payload.rubric_items ? toRubricPayload(payload.rubric_items) : undefined,
    };
    const res = await apiClient.post<ApiResponse<CompanyEvaluation>>(
      `/internship-placements/${placementId}/evaluation`,
      body,
    );
    return res.data.data;
  },

  async verifySubmission(
    submissionId: string,
    payload: { decision: 'VERIFIED' | 'CHANGES_REQUESTED'; reason: string; expected_revision: string },
  ) {
    const res = await apiClient.patch<ApiResponse<InternshipSubmission>>(
      `/internship-submissions/${submissionId}/verify`,
      payload,
    );
    return res.data.data;
  },

  async verifyCompanyEvaluation(
    evaluationId: string,
    payload: {
      decision: 'VERIFIED' | 'CHANGES_REQUESTED';
      score?: string;
      evaluator_name?: string;
      reason: string;
      expected_revision: string;
      expected_submission_revision: string;
      rubric_items?: import('../../types').RubricCriterionItem[];
      rubric_json?: Record<string, unknown>;
    },
  ) {
    const body = {
      ...payload,
      rubric_items: payload.rubric_items ? toRubricPayload(payload.rubric_items) : undefined,
    };
    const res = await apiClient.patch<ApiResponse<CompanyEvaluation>>(
      `/company-evaluations/${evaluationId}/verify`,
      body,
    );
    return res.data.data;
  },

  async listPartnerships() {
    const res = await apiClient.get<ApiResponse<EnterprisePartnership[]>>(
      '/enterprise-partnerships',
    );
    return res.data.data;
  },

  async createPartnership(
    payload: Partial<EnterprisePartnership> & {
      address?: string;
      reason?: string;
      contact_name?: string;
      contact_phone?: string;
      website?: string;
    },
  ) {
    const res = await apiClient.post<ApiResponse<EnterprisePartnership>>(
      '/enterprise-partnerships',
      payload,
    );
    return res.data.data;
  },

  async approvePartnership(
    id: string,
    payload: { expected_revision: string; reason: string },
  ) {
    const res = await apiClient.patch<ApiResponse<EnterprisePartnership>>(
      `/enterprise-partnerships/${id}/approve`,
      payload,
    );
    return res.data.data;
  },

  async inviteEnterpriseMember(
    id: string,
    payload: {
      email?: string;
      user_id?: string;
      username?: string;
      full_name?: string;
      member_role?: 'ADMIN' | 'RECRUITER' | 'SUPERVISOR' | 'VIEWER';
    },
  ) {
    const res = await apiClient.post<
      ApiResponse<{ invited: boolean; username?: string; email?: string; message: string }>
    >(`/enterprise-partnerships/${id}/invite-member`, payload);
    return res.data.data;
  },

  async activateEnterpriseMember(token: string) {
    const res = await apiClient.post<ApiResponse<{ activated: boolean; enterprise_id: string }>>(
      '/enterprise-partnerships/activate-member',
      { token },
    );
    return res.data.data;
  },

};
