import { apiClient } from '../../lib/api-client';
import type { ApiResponse } from '../../types';

export interface CloSummaryItem {
  clo: string;
  plo: string;
  label: string;
  avg_attainment_pct: number;
  student_count: number;
  achieved_count: number;
}

export interface PloSummaryItem {
  plo: string;
  avg_attainment_pct: number;
  sample_count: number;
  achieved_count: number;
}

export interface CloPloStudentRow {
  student_code: string;
  student_name: string;
  class_code: string;
  offering_id: string;
  offering_name: string;
  final_display_score: number | null;
  letter_grade: string | null;
  gpa_4: number | null;
  grade_status: string;
  enrollment_status: string;
  overall_attainment_pct: number;
  clos: Record<
    string,
    {
      plo: string;
      label: string;
      score: number;
      max_score: number;
      attainment_pct: number;
      achieved: boolean;
      sources: string[];
    }
  >;
}

export interface CloPloReportData {
  total_students: number;
  students: CloPloStudentRow[];
  clo_summary: CloSummaryItem[];
  plo_summary: PloSummaryItem[];
}

export const reportsApi = {
  async getCloPloReport(offeringId?: string, includeArchived?: boolean) {
    const res = await apiClient.get<ApiResponse<CloPloReportData>>('/reports/clo-plo', {
      params: {
        ...(offeringId ? { offering_id: offeringId } : {}),
        ...(includeArchived ? { include_archived: true } : {}),
      },
    });
    return res.data.data;
  },

  async downloadCloPloCsv(offeringId?: string, includeArchived?: boolean) {
    const res = await apiClient.get<Blob>('/reports/clo-plo.csv', {
      params: {
        ...(offeringId ? { offering_id: offeringId } : {}),
        ...(includeArchived ? { include_archived: true } : {}),
      },
      responseType: 'blob',
    });
    const url = URL.createObjectURL(res.data);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'clo-plo-report.csv';
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};
