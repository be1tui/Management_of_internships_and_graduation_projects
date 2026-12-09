import { apiClient } from '../../lib/api-client';
import { toRubricPayload } from '../../components/forms/RubricForm';
import type {
  ApiResponse,
  CouncilScore,
  DefensePanel,
  DefenseSchedule,
  RubricCriterionItem,
} from '../../types';

export interface OfficialMinutesData {
  template_code: string;
  institution_name: string;
  course_name: string;
  schedule_id: string;
  offering_name: string;
  faculty_name: string;
  academic_year: string;
  semester: number;
  panel_name: string;
  location: string;
  room: string;
  start_at: string;
  end_at: string;
  schedule_status: string;
  student: { student_code: string; full_name: string; class_code: string };
  topic_title: string;
  advisor: {
    full_name: string;
    staff_code: string;
    score: number | null;
    recommendation: string | null;
    comments: string | null;
  };
  reviewer: {
    full_name: string;
    staff_code: string;
    score: number | null;
    conclusion: string | null;
    comments: string | null;
  } | null;
  members: Array<{ id: string; staff_id: string; role: string; full_name: string; staff_code: string }>;
  scores: Array<{
    id: string;
    member_id: string;
    final_score: number | null;
    status: string;
    notes: string | null;
    submitted_at: string | null;
    staff_id: string;
    member_role: string;
    member_name: string;
    staff_code: string;
  }>;
  average_score: number | null;
  average_score_words: string;
  minutes: {
    id: string;
    conclusion: string;
    notes: string | null;
    attendance_json: Record<string, unknown>;
    confirmed_at: string | null;
  } | null;
  signatures: Array<{ role: string; title: string }>;
}

export interface DefenseOfferingItem {
  id: string;
  name: string;
  status: string;
  faculty_id: string;
  faculty_name: string;
  academic_year?: string;
  semester?: number;
  start_at: string;
  end_at: string;
  reviewer_required: boolean;
}

export interface OfferingScopeParams {
  offering_id?: string;
  include_archived?: boolean;
}

export const defensesApi = {
  async listOfferings(params?: { include_archived?: boolean }) {
    const res = await apiClient.get<ApiResponse<DefenseOfferingItem[]>>('/defense/offerings', {
      params,
    });
    return res.data.data;
  },

  async listPanels(params?: OfferingScopeParams) {
    const res = await apiClient.get<ApiResponse<DefensePanel[]>>('/defense/panels', { params });
    return res.data.data;
  },

  async createPanel(payload: {
    offering_id?: string;
    name: string;
    location: string;
    session_at: string;
    member_ids: Array<{
      staff_id: string;
      role: 'CHAIR' | 'SECRETARY' | 'REVIEWER' | 'MEMBER';
    }>;
  }) {
    const res = await apiClient.post<ApiResponse<DefensePanel>>('/defense/panels', payload);
    return res.data.data;
  },

  async listSchedules(scope?: 'council' | 'student' | 'faculty', extra?: OfferingScopeParams) {
    const res = await apiClient.get<ApiResponse<DefenseSchedule[]>>('/defense/schedules', {
      params: { scope, ...extra },
    });
    return res.data.data;
  },

  async createSchedule(payload: {
    panel_id: string;
    assignment_id: string;
    start_at: string;
    end_at: string;
    room: string;
  }) {
    const res = await apiClient.post<ApiResponse<DefenseSchedule>>('/defense/schedules', payload);
    return res.data.data;
  },

  async reschedule(
    scheduleId: string,
    payload: { status: DefenseSchedule['status']; reason: string },
  ) {
    const res = await apiClient.patch<ApiResponse<DefenseSchedule>>(
      `/defense/schedules/${scheduleId}/reschedule`,
      payload,
    );
    return res.data.data;
  },

  async submitCouncilScore(
    scheduleId: string,
    payload: { rubric_items: RubricCriterionItem[]; notes: string; confirm?: boolean },
  ) {
    const res = await apiClient.post<ApiResponse<CouncilScore>>(
      `/defense/schedules/${scheduleId}/scores`,
      { ...payload, rubric_items: toRubricPayload(payload.rubric_items) },
    );
    return res.data.data;
  },

  async saveMinutes(
    scheduleId: string,
    payload: { conclusion: 'PASS' | 'FAIL' | 'NEEDS_REVISION' | 'POSTPONED'; notes: string },
  ) {
    const res = await apiClient.post<ApiResponse<DefenseSchedule>>(
      `/defense/schedules/${scheduleId}/minutes`,
      payload,
    );
    return res.data.data;
  },

  async closeSession(scheduleId: string) {
    const res = await apiClient.patch<ApiResponse<DefenseSchedule>>(
      `/defense/schedules/${scheduleId}/close`,
    );
    return res.data.data;
  },

  async getOfficialMinutes(scheduleId: string) {
    const res = await apiClient.get<ApiResponse<OfficialMinutesData>>(
      `/defense/schedules/${scheduleId}/official-minutes`,
    );
    return res.data.data;
  },
};
