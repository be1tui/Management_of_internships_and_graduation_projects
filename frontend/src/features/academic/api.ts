import { apiClient } from '../../lib/api-client';
import type { AcademicTerm, ApiResponse } from '../../types';

export interface AcademicCatalog {
  faculties: Array<{ id: string; code: string; name: string }>;
  programs: Array<{ id: string; faculty_id: string; code: string; name: string }>;
  classes: Array<{ id: string; faculty_id: string; program_id: string; code: string; cohort: string }>;
  terms: AcademicTerm[];
}

export interface AccountImportRow {
  line: number;
  student_code: string;
  full_name: string;
  email: string;
  username: string;
  action: 'CREATE' | 'SKIP_EXISTING' | 'INVALID';
  user_id: string | null;
  errors: string[];
}

export interface AccountImportResult {
  rows?: AccountImportRow[];
  preview_token?: string | null;
  error_count: number;
  imported_count: number;
  skipped_count?: number;
  invitations_sent: number;
  created_user_ids?: string[];
  message?: string;
}

export const academicApi = {
  async catalog() {
    const res = await apiClient.get<ApiResponse<AcademicCatalog>>('/academic/catalog');
    return res.data.data;
  },
  async importStudentAccounts(input: { classId: string; reason: string; sourceVerified: boolean; source: string | File; mode: 'PREVIEW' | 'COMMIT'; previewToken?: string }) {
    const form = new FormData();
    form.append('class_id', input.classId);
    form.append('reason', input.reason);
    form.append('source_verified', String(input.sourceVerified));
    form.append('mode', input.mode);
    form.append('file', input.source instanceof File ? input.source : new File([input.source], 'official.csv', { type: 'text/csv' }));
    if (input.previewToken) form.append('preview_token', input.previewToken);
    const res = await apiClient.post<ApiResponse<AccountImportResult>>('/academic/student-accounts/import-file', form, { headers: { 'Content-Type': 'multipart/form-data' } });
    return res.data.data;
  },
  async sendStudentInvitation(userId: string) {
    const res = await apiClient.post<ApiResponse<{ sent: boolean; message: string }>>(`/academic/student-accounts/${userId}/send-invite`);
    return res.data.data;
  },
};
