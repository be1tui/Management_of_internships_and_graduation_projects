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

export const thesesApi = {
  async listTopics() {
    const res = await apiClient.get<ApiResponse<ThesisTopic[]>>('/thesis/topics');
    return res.data.data;
  },

  async listAdvisors() {
    const res = await apiClient.get<ApiResponse<StaffProfile[]>>('/thesis/advisors');
    return res.data.data;
  },

  async listStaffByRole(role: 'ADVISOR' | 'REVIEWER' | 'PANEL') {
    const res = await apiClient.get<ApiResponse<StaffLookupItem[]>>('/thesis/staff', {
      params: { role },
    });
    return res.data.data;
  },

  async getFacultyReviewBoard(offeringId?: string) {
    const res = await apiClient.get<ApiResponse<FacultyReviewBoardItem[]>>(
      '/thesis/faculty-review-board',
      { params: offeringId ? { offering_id: offeringId } : undefined },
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

  async listProposals(scope?: 'student' | 'advisor' | 'faculty') {
    const res = await apiClient.get<ApiResponse<TopicProposal[]>>('/thesis/proposals', {
      params: { scope },
    });
    return res.data.data;
  },

  async createProposal(payload: {
    advisor_id: string;
    proposed_title: string;
    objectives: string;
    scope: string;
    features?: string;
    technology_stack?: string;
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

  async listAssignments(scope?: 'student' | 'advisor' | 'faculty') {
    const res = await apiClient.get<ApiResponse<ThesisAssignment[]>>('/thesis/assignments', {
      params: { scope },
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

  async getThesisSubmission(assignmentId: string) {
    const res = await apiClient.get<ApiResponse<ThesisSubmission | null>>(
      `/thesis/assignments/${assignmentId}/submissions`,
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

  async listReviewerAssignments(scope?: 'me' | 'faculty') {
    const res = await apiClient.get<ApiResponse<ReviewerAssignment[]>>('/reviewer-assignments', {
      params: { scope },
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
