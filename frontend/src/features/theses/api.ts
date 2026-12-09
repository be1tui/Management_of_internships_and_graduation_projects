import { apiClient } from '../../lib/api-client';
import { toRubricPayload } from '../../components/forms/RubricForm';
import type {
  AdvisorEvaluation,
  ApiResponse,
  ReviewerAssignment,
  RubricCriterionItem,
  StaffProfile,
  ThesisAssignment,
  ThesisSubmission,
  ThesisTopic,
  TopicProposal,
  WeeklyReport,
  WeeklyReviewDecision,
} from '../../types';

export interface StaffLookupItem {
  id: string;
  staff_code: string;
  full_name: string;
  faculty_id: string;
  email: string;
}

export interface DefenseGateChecks {
  internship_approved: boolean;
  final_submission_verified: boolean;
  advisor_ready: boolean;
  reviewer_required: boolean;
  reviewer_accepted: boolean;
  all_passed: boolean;
  missing_reasons: string[];
}

export interface FacultyReviewBoardItem {
  id: string;
  enrollment_id: string;
  offering_id: string;
  offering_name: string;
  reviewer_required: boolean;
  advisor_id: string;
  advisor_name: string;
  advisor_code: string;
  student_id: string;
  student_code: string;
  student_name: string;
  topic_title: string;
  defense_eligibility: 'READY' | 'NOT_READY' | 'HOLD';
  submission_id: string | null;
  submission_status: string | null;
  submission_revision_no: number | null;
  submission_report_file_id: string | null;
  submission_report_file_name: string | null;
  internship_grade_status: string | null;
  internship_score: number | null;
  advisor_eval_status: string | null;
  advisor_score: number | null;
  advisor_recommendation: string | null;
  reviewer_assignment_id: string | null;
  reviewer_assignment_status: string | null;
  reviewer_id: string | null;
  reviewer_name: string | null;
  reviewer_conclusion: string | null;
  reviewer_score: number | null;
  gate_checks: DefenseGateChecks;
}

export interface AssignedStaffMember {
  user_id: string;
  full_name: string;
  email?: string | null;
  phone?: string | null;
  staff_code?: string | null;
  title?: string | null;
  expertise?: string | null;
}

export interface StudentMyStaff {
  enrollment_id: string;
  offering_id: string;
  offering_name: string;
  assigned_advisor: AssignedStaffMember | null;
  assigned_reviewer: AssignedStaffMember | null;
}

export type GpaTierCode = 'EXCELLENT' | 'GOOD' | 'FAIR' | 'AVERAGE' | 'WEAK' | 'UNKNOWN';

export interface FacultyEnrollmentRow {
  enrollment_id: string;
  offering_id: string;
  faculty_id: string;
  student_id: string;
  offering_name: string;
  student_name: string;
  student_email?: string | null;
  student_code: string;
  gpa?: number | null;
  gpa_tier?: GpaTierCode;
  gpa_tier_label?: string;
  skills?: string | null;
  program_name?: string | null;
  latest_cv_file_id?: string | null;
  latest_cv_file_name?: string | null;
  latest_cv_version?: number | null;
  class_code?: string | null;
  assigned_advisor_id?: string | null;
  advisor_name?: string | null;
  advisor_title?: string | null;
  proposal_id?: string | null;
  proposal_status?: string | null;
  proposed_title?: string | null;
  assignment_id?: string | null;
  topic_title?: string | null;
  defense_eligibility?: string | null;
}

export interface AdvisorStudentRow {
  enrollment_id: string;
  offering_id: string;
  offering_name: string;
  student_id: string;
  student_name: string;
  student_code: string;
  gpa?: number | null;
  gpa_tier?: GpaTierCode;
  gpa_tier_label?: string;
  skills?: string | null;
  program_name?: string | null;
  latest_cv_file_id?: string | null;
  latest_cv_file_name?: string | null;
  class_code?: string | null;
  student_email?: string | null;
  assigned_advisor_id: string;
  proposal_id?: string | null;
  proposal_status?: string | null;
  proposed_title?: string | null;
  assignment_id?: string | null;
  topic_title?: string | null;
  defense_eligibility?: string | null;
  eligibility_reason?: string | null;
}

export type AutoAssignMode = 'UNASSIGNED_ONLY';

export interface AutoAssignAdvisorSummary {
  advisor_id: string;
  staff_code: string;
  full_name: string;
  title?: string | null;
  expertise?: string | null;
  max_supervisions: number | null;
  other_offering_supervisions: number;
  effective_cap: number;
  excluded: boolean;
  existing_count: number;
  assigned_new_count: number;
  total_in_offering: number;
  tier_counts: Record<GpaTierCode, number>;
}

export interface AutoAssignProposalItem {
  enrollment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code?: string | null;
  program_name?: string | null;
  gpa: number | null;
  gpa_tier: GpaTierCode;
  gpa_tier_label: string;
  skills?: string | null;
  has_cv: boolean;
  cv_file_id?: string | null;
  cv_file_name?: string | null;
  cv_status: 'READ' | 'UNREADABLE' | 'NO_CV';
  extracted_keywords: string[];
  profile_score: number;
  previous_advisor_id?: string | null;
  advisor_id: string;
  advisor_code: string;
  advisor_name: string;
  advisor_title?: string | null;
  match_score: number;
  matched_keywords: string[];
  reason: string;
}

export interface AutoAssignUnassignedItem {
  enrollment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code?: string | null;
  gpa: number | null;
  gpa_tier: GpaTierCode;
  gpa_tier_label: string;
  cv_status: string;
  reason: string;
}

export interface AutoAssignPreviewResponse {
  offering_id: string;
  offering_name: string;
  faculty_id: string;
  faculty_name: string;
  max_students_per_advisor: number;
  mode: AutoAssignMode;
  excluded_advisor_ids: string[];
  summary: {
    total_active_enrollments: number;
    fixed_count: number;
    target_count: number;
    assigned_count: number;
    unassigned_count: number;
    tier_distribution: Record<GpaTierCode, number>;
  };
  advisor_summaries: AutoAssignAdvisorSummary[];
  proposals: AutoAssignProposalItem[];
  unassigned: AutoAssignUnassignedItem[];
}

export interface AutoAssignCommitResponse {
  offering_id: string;
  offering_name: string;
  updated_count: number;
  advisor_summaries: AutoAssignAdvisorSummary[];
}

export type AdvisorHistoryAction =
  | 'ENROLLMENT_ADVISOR_ASSIGNED'
  | 'ENROLLMENT_ADVISOR_REASSIGNED'
  | 'ENROLLMENT_ADVISOR_UNASSIGNED';

export type AdvisorHistorySource =
  | 'MANUAL'
  | 'BULK'
  | 'EXCEL'
  | 'AUTO_ASSIGN'
  | 'ASSIGNMENT_REASSIGN'
  | 'ROLLBACK';

export interface RollbackAdvisorAssignmentsResponse {
  offering_id: string;
  offering_name: string;
  reverted_count: number;
  skipped_count: number;
  reverted_enrollment_ids: string[];
  skipped: Array<{
    enrollment_id: string;
    student_code: string;
    student_name: string;
    code?: string;
    reason: string;
  }>;
}

export interface AdvisorHistoryRow {
  id: string;
  created_at: string | null;
  action: AdvisorHistoryAction;
  source: string;
  enrollment_id: string;
  offering_id: string;
  offering_name: string;
  student_id: string;
  student_code: string;
  student_name: string;
  actor_id: string | null;
  actor_name: string | null;
  from_advisor_id: string | null;
  from_advisor_name: string | null;
  from_advisor_code: string | null;
  to_advisor_id: string | null;
  to_advisor_name: string | null;
  to_advisor_code: string | null;
  reason: string | null;
}

export const thesesApi = {
  async listTopics() {
    const res = await apiClient.get<ApiResponse<ThesisTopic[]>>('/thesis/topics');
    return res.data.data;
  },

  async listAdvisors(offeringId?: string) {
    const res = await apiClient.get<ApiResponse<StaffProfile[]>>('/thesis/advisors', {
      params: offeringId ? { offering_id: offeringId } : undefined,
    });
    return res.data.data;
  },

  async getMyStaff() {
    const res = await apiClient.get<ApiResponse<StudentMyStaff | null>>('/thesis/my-staff');
    return res.data.data;
  },

  async listAdvisorStudents() {
    const res = await apiClient.get<ApiResponse<AdvisorStudentRow[]>>('/thesis/advisor/students');
    return res.data.data;
  },

  async listFacultyEnrollments(offeringId?: string) {
    const res = await apiClient.get<ApiResponse<FacultyEnrollmentRow[]>>(
      '/thesis/faculty/enrollments',
      { params: offeringId ? { offering_id: offeringId } : undefined },
    );
    return res.data.data;
  },

  async listAdvisorHistory(params?: {
    offering_id?: string;
    enrollment_id?: string;
    action?: AdvisorHistoryAction;
    source?: AdvisorHistorySource;
    advisor_id?: string;
    limit?: number;
  }) {
    const res = await apiClient.get<ApiResponse<AdvisorHistoryRow[]>>(
      '/thesis/faculty/advisor-history',
      { params },
    );
    return res.data.data;
  },

  async assignEnrollmentStaff(
    enrollmentId: string,
    payload: { advisor_id?: string | null; unassign_advisor?: boolean; reason?: string },
  ) {
    const res = await apiClient.patch<ApiResponse<FacultyEnrollmentRow>>(
      `/thesis/faculty/enrollments/${enrollmentId}/staff`,
      payload,
    );
    return res.data.data;
  },

  async bulkAssignEnrollmentStaff(payload: {
    enrollment_ids: string[];
    advisor_id: string;
    reason?: string;
  }) {
    const res = await apiClient.post<ApiResponse<FacultyEnrollmentRow[]>>(
      '/thesis/faculty/enrollments/bulk-assign',
      payload,
    );
    return res.data.data;
  },

  async previewAutoAssign(payload: {
    offering_id: string;
    max_students_per_advisor: number;
    mode: AutoAssignMode;
    excluded_advisor_ids?: string[];
  }) {
    const res = await apiClient.post<ApiResponse<AutoAssignPreviewResponse>>(
      '/thesis/faculty/enrollments/auto-assign/preview',
      payload,
    );
    return res.data.data;
  },

  async commitAutoAssign(payload: {
    offering_id: string;
    max_students_per_advisor: number;
    mode: AutoAssignMode;
    excluded_advisor_ids?: string[];
    assignments: Array<{ enrollment_id: string; advisor_id: string }>;
    reason?: string;
  }) {
    const res = await apiClient.post<ApiResponse<AutoAssignCommitResponse>>(
      '/thesis/faculty/enrollments/auto-assign/commit',
      payload,
    );
    return res.data.data;
  },

  async rollbackOfferingAdvisors(payload: {
    offering_id: string;
    reason: string;
    enrollment_ids?: string[];
  }) {
    const res = await apiClient.post<ApiResponse<RollbackAdvisorAssignmentsResponse>>(
      '/thesis/faculty/enrollments/rollback-advisors',
      payload,
    );
    return res.data.data;
  },

  async exportEnrollmentTemplate(offeringId?: string) {
    const res = await apiClient.get<Blob>('/thesis/faculty/enrollments/export-template', {
      params: offeringId ? { offering_id: offeringId } : undefined,
      responseType: 'blob',
    });
    return res.data;
  },

  async importEnrollmentExcel(file: File, offeringId?: string) {
    const formData = new FormData();
    formData.append('file', file);
    if (offeringId) {
      formData.append('offering_id', offeringId);
    }
    const res = await apiClient.post<
      ApiResponse<{ updated_count: number; items: FacultyEnrollmentRow[] }>
    >('/thesis/faculty/enrollments/import-excel', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return res.data.data;
  },

  async listStaffByRole(role: 'ADVISOR' | 'REVIEWER' | 'PANEL') {
    const res = await apiClient.get<ApiResponse<StaffLookupItem[]>>('/thesis/staff', {
      params: { role },
    });
    return res.data.data;
  },

  async getFacultyReviewBoard(offeringId?: string, includeArchived?: boolean) {
    const res = await apiClient.get<ApiResponse<FacultyReviewBoardItem[]>>(
      '/thesis/faculty-review-board',
      {
        params: {
          ...(offeringId ? { offering_id: offeringId } : {}),
          ...(includeArchived ? { include_archived: true } : {}),
        },
      },
    );
    return res.data.data;
  },

  async verifyThesisSubmission(
    submissionId: string,
    payload: { decision: 'VERIFIED' | 'CHANGES_REQUESTED'; reason: string },
  ) {
    const res = await apiClient.patch<ApiResponse<ThesisSubmission>>(
      `/thesis/submissions/${submissionId}/verify`,
      payload,
    );
    return res.data.data;
  },

  async listProposals(
    scope?: 'student' | 'advisor' | 'faculty',
    extra?: { offering_id?: string; include_archived?: boolean },
  ) {
    const res = await apiClient.get<ApiResponse<TopicProposal[]>>('/thesis/proposals', {
      params: { scope, ...extra },
    });
    return res.data.data;
  },

  async createProposal(payload: {
    advisor_id?: string;
    proposed_title: string;
    english_title?: string;
    problem_statement?: string;
    objectives: string;
    scope: string;
    features?: string;
    technology_stack?: string;
    keywords?: string;
    preliminary_plan?: string;
    docx_file_id: string;
    enrollment_id?: string;
    submit_now?: boolean;
    proposal_id?: string;
  }) {
    const res = await apiClient.post<ApiResponse<TopicProposal>>('/thesis/proposals', payload);
    return res.data.data;
  },

  async advisorReviewProposal(
    id: string,
    payload: { decision: 'ADVISOR_APPROVED' | 'CHANGES_REQUESTED' | 'REJECTED'; reason?: string },
  ) {
    const res = await apiClient.patch<ApiResponse<TopicProposal>>(
      `/thesis/proposals/${id}/advisor-review`,
      payload,
    );
    return res.data.data;
  },

  async facultyApproveProposal(
    id: string,
    payload: { decision: 'FACULTY_APPROVED' | 'REJECTED'; reason?: string },
  ) {
    const res = await apiClient.patch<ApiResponse<TopicProposal>>(
      `/thesis/proposals/${id}/faculty-approve`,
      payload,
    );
    return res.data.data;
  },

  async listAssignments(
    scope?: 'student' | 'advisor' | 'faculty',
    extra?: { offering_id?: string; include_archived?: boolean },
  ) {
    const res = await apiClient.get<ApiResponse<ThesisAssignment[]>>('/thesis/assignments', {
      params: { scope, ...extra },
    });
    return res.data.data;
  },

  async reassignAdvisor(assignmentId: string, advisorId: string) {
    const res = await apiClient.patch<ApiResponse<ThesisAssignment>>(
      `/thesis/assignments/${assignmentId}/advisor`,
      { advisor_id: advisorId },
    );
    return res.data.data;
  },

  async setDefenseEligibility(
    assignmentId: string,
    payload: { defense_eligibility: 'READY' | 'NOT_READY'; reason: string },
  ) {
    const res = await apiClient.patch<ApiResponse<ThesisAssignment>>(
      `/thesis/assignments/${assignmentId}/defense-eligibility`,
      payload,
    );
    return res.data.data;
  },

  async getWeeklyCalendar(assignmentId: string) {
    const res = await apiClient.get<ApiResponse<WeeklyReport[]>>(
      `/thesis/assignments/${assignmentId}/weekly-calendar`,
    );
    return res.data.data;
  },

  async listWeeklyReports(scope?: 'advisor' | 'faculty') {
    const res = await apiClient.get<ApiResponse<WeeklyReport[]>>('/weekly-reports', {
      params: { scope },
    });
    return res.data.data;
  },

  async createWeeklyReportVersion(
    assignmentId: string,
    weekNo: number,
    payload: {
      completed_tasks: string;
      issues: string;
      next_plan: string;
      progress_percent: number;
      evidences: Array<{
        type: 'FILE' | 'GITHUB';
        file_id?: string;
        github_url?: string;
        branch?: string;
        commit_sha?: string;
        pull_request_url?: string;
        evidence_note?: string;
      }>;
      submit_now?: boolean;
    },
  ) {
    const res = await apiClient.post<ApiResponse<WeeklyReport>>(
      `/thesis/assignments/${assignmentId}/weekly-reports/${weekNo}/versions`,
      payload,
    );
    return res.data.data;
  },

  async reviewWeeklyVersion(
    versionId: string,
    payload: { decision: WeeklyReviewDecision; comment: string; revision_due_at?: string },
  ) {
    const res = await apiClient.post<ApiResponse<WeeklyReport>>(
      `/weekly-report-versions/${versionId}/review`,
      payload,
    );
    return res.data.data;
  },

  async getThesisSubmission(assignmentId: string, signal?: AbortSignal) {
    const res = await apiClient.get<ApiResponse<ThesisSubmission | null>>(
      `/thesis/assignments/${assignmentId}/submissions`,
      { signal },
    );
    return res.data.data;
  },

  async submitThesisFinal(
    assignmentId: string,
    payload: {
      report_file_id: string;
      slide_file_id?: string;
      product_url?: string;
      github_url?: string;
      commit_sha?: string;
    },
  ) {
    const res = await apiClient.post<ApiResponse<ThesisSubmission>>(
      `/thesis/assignments/${assignmentId}/submissions`,
      payload,
    );
    return res.data.data;
  },

  async listAdvisorEvaluations() {
    const res = await apiClient.get<ApiResponse<AdvisorEvaluation[]>>('/advisor-evaluations');
    return res.data.data;
  },

  async submitAdvisorEvaluation(
    assignmentId: string,
    payload: {
      rubric_items: RubricCriterionItem[];
      defense_recommendation: 'READY' | 'NOT_READY' | 'NEEDS_REVISION';
      comments: string;
    },
  ) {
    const res = await apiClient.post<ApiResponse<AdvisorEvaluation>>(
      `/thesis/assignments/${assignmentId}/advisor-evaluation`,
      { ...payload, rubric_items: toRubricPayload(payload.rubric_items) },
    );
    return res.data.data;
  },
  async listReviewerAssignments(
    scope?: 'me' | 'faculty',
    extra?: { offering_id?: string; include_archived?: boolean },
  ) {
    const res = await apiClient.get<ApiResponse<ReviewerAssignment[]>>('/reviewer-assignments', {
      params: { scope, ...extra },
    });
    return res.data.data;
  },

  async assignReviewer(assignmentId: string, reviewerId: string) {
    const res = await apiClient.post<ApiResponse<ReviewerAssignment>>('/reviewer-assignments', {
      assignment_id: assignmentId,
      reviewer_id: reviewerId,
    });
    return res.data.data;
  },

  async submitReviewerEvaluation(
    reviewerAssignmentId: string,
    payload: {
      conclusion: 'ACCEPT' | 'REVISION_REQUIRED' | 'NOT_READY';
      comments: string;
      rubric_items: RubricCriterionItem[];
    },
  ) {
    const res = await apiClient.post<ApiResponse<ReviewerAssignment>>(
      `/reviewer-assignments/${reviewerAssignmentId}/evaluation`,
      { ...payload, rubric_items: toRubricPayload(payload.rubric_items) },
    );
    return res.data.data;
  },
};
