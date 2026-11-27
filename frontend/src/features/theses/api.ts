import { apiClient } from '../../lib/api-client';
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

export interface FacultyEnrollmentRow {
  enrollment_id: string;
  offering_id: string;
  student_id: string;
  offering_name: string;
  student_name: string;
  student_email?: string | null;
  student_code: string;
  class_code?: string | null;
  assigned_advisor_id?: string | null;
  advisor_name?: string | null;
  advisor_title?: string | null;
  assigned_reviewer_id?: string | null;
  reviewer_name?: string | null;
  reviewer_title?: string | null;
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
  class_code?: string | null;
  student_email?: string | null;
  assigned_advisor_id: string;
  assigned_reviewer_id?: string | null;
  reviewer_name?: string | null;
  proposal_id?: string | null;
  proposal_status?: string | null;
  proposed_title?: string | null;
  assignment_id?: string | null;
  topic_title?: string | null;
  defense_eligibility?: string | null;
  eligibility_reason?: string | null;
}

export interface ReviewerStudentRow {
  enrollment_id: string;
  offering_id: string;
  offering_name: string;
  student_id: string;
  student_name: string;
  student_code: string;
  class_code?: string | null;
  student_email?: string | null;
  assigned_advisor_id?: string | null;
  advisor_name?: string | null;
  assignment_id?: string | null;
  topic_title?: string | null;
  submission_status?: string | null;
  reviewer_assignment_id?: string | null;
  review_status?: string | null;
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

  async listReviewers() {
    const res = await apiClient.get<ApiResponse<StaffProfile[]>>('/thesis/reviewers');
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

  async listReviewerStudents() {
    const res = await apiClient.get<ApiResponse<ReviewerStudentRow[]>>('/thesis/reviewer/students');
    return res.data.data;
  },

  async listFacultyEnrollments(offeringId?: string) {
    const res = await apiClient.get<ApiResponse<FacultyEnrollmentRow[]>>(
      '/thesis/faculty/enrollments',
      { params: offeringId ? { offering_id: offeringId } : undefined },
    );
    return res.data.data;
  },

  async assignEnrollmentStaff(
    enrollmentId: string,
    payload: { advisor_id?: string | null; reviewer_id?: string | null; reason?: string },
  ) {
    const res = await apiClient.patch<ApiResponse<FacultyEnrollmentRow>>(
      `/thesis/faculty/enrollments/${enrollmentId}/staff`,
      payload,
    );
    return res.data.data;
  },

  async bulkAssignEnrollmentStaff(payload: {
    enrollment_ids: string[];
    advisor_id?: string | null;
    reviewer_id?: string | null;
    reason?: string;
  }) {
    const res = await apiClient.post<ApiResponse<FacultyEnrollmentRow[]>>(
      '/thesis/faculty/enrollments/bulk-assign',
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

  async listProposals(scope?: 'student' | 'advisor' | 'faculty') {
    const res = await apiClient.get<ApiResponse<TopicProposal[]>>('/thesis/proposals', {
      params: { scope },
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
      payload,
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
      payload,
    );
    return res.data.data;
  },
};
