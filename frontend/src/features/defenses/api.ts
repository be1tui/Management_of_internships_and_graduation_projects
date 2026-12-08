import { apiClient } from '../../lib/api-client';
import { toRubricPayload } from '../../components/forms/RubricForm';
import type {
  ApiResponse,
  CouncilScore,
  DefensePanel,
  DefenseSchedule,
  RubricCriterionItem,
} from '../../types';

export interface DefenseOfferingItem {
  id: string;
  name: string;
  status: string;
  faculty_id: string;
  faculty_name: string;
  start_at: string;
  end_at: string;
  reviewer_required: boolean;
}

export const defensesApi = {
  async listOfferings() {
    const res = await apiClient.get<ApiResponse<DefenseOfferingItem[]>>('/defense/offerings');
    return res.data.data;
  },

  async listPanels() {
    const res = await apiClient.get<ApiResponse<DefensePanel[]>>('/defense/panels');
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

  async listSchedules(scope?: 'council' | 'student' | 'faculty') {
    const res = await apiClient.get<ApiResponse<DefenseSchedule[]>>('/defense/schedules', {
      params: { scope },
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
};
