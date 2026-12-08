import { apiClient } from '../../lib/api-client';
import type { AcademicTerm, ApiResponse, UserStatus } from '../../types';

interface CatalogDecision { expected_revision: string; reason: string }

export interface StaffProfile {
  user_id: string; staff_code: string; faculty_id: string; faculty_name: string;
  full_name: string | null; title: string | null; expertise: string | null; max_supervisions: number | null;
  username: string; email: string; account_status: UserStatus; revision: string;
}
export interface StaffFields { full_name: string; title: string | null; expertise: string | null; max_supervisions: number | null }
export interface StaffCandidate { id: string; username: string; email: string; status: 'INVITED' | 'ACTIVE' }

export interface StudentProfile {
  user_id: string; student_code: string; full_name: string; class_id: string; class_code: string;
  cohort: string; faculty_id: string; faculty_name: string; username: string; email: string;
  gpa: number | null; account_status: UserStatus; revision: string;
}

export interface AcademicCatalog {
  faculties: Array<{ id: string; code: string; name: string; revision: string }>;
  programs: Array<{ id: string; faculty_id: string; code: string; name: string; revision: string }>;
  classes: Array<{ id: string; faculty_id: string; program_id: string; code: string; cohort: string; revision: string }>;
  terms: Array<AcademicTerm & { revision: string }>;
}

export type EligibilityStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'OVERRIDDEN';
export interface EligibilityCheck {
  id: string;
  student_code: string;
  student_name: string;
  status: EligibilityStatus;
  source: string;
  reason: string | null;
  reviewer_name: string | null;
  updated_at: string;
}
export interface EligibilityPreview {
  rows?: Array<{ line: number; student_code: string; full_name: string | null; errors: string[] }>;
  error_count: number;
  imported_count: number;
  preview_token?: string | null;
}

export interface AccountImportRow {
  line: number;
  student_code: string;
  full_name: string;
  email: string;
  username: string;
  gpa: number | null;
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

export interface UnifiedStudentImportRow {
  line: number;
  student_code: string;
  full_name: string;
  email: string;
  username: string;
  class_code: string;
  eligible_status: string;
  reason: string;
  gpa: number | null;
  account_action: 'CREATE' | 'SKIP_EXISTING' | 'INVALID';
  enrollment_action: 'CREATE' | 'SKIP_ACTIVE' | 'ELIGIBILITY_ONLY' | 'INVALID';
  errors: string[];
}

export interface UnifiedStudentImportResult {
  rows?: UnifiedStudentImportRow[];
  preview_token?: string | null;
  error_count: number;
  imported_count: number;
  enrolled_count: number;
  skipped_count: number;
  created_user_ids: string[];
  message?: string;
}

export const academicApi = {
  async staffProfiles(params: { faculty_id: string; page: number; page_size: number; search?: string; sort?: string }) {
    return (await apiClient.get<ApiResponse<StaffProfile[]>>('/academic/staff', { params })).data;
  },
  async staffCandidates(params: { faculty_id: string; page: number; page_size: number; search?: string }) {
    return (await apiClient.get<ApiResponse<StaffCandidate[]>>('/academic/staff/candidates', { params })).data;
  },
  async createStaff(input: StaffFields & { user_id: string; faculty_id: string; staff_code: string; reason: string }) {
    return (await apiClient.post<ApiResponse<StaffProfile>>('/academic/staff', input)).data.data;
  },
  async editStaff(userId: string, input: StaffFields & CatalogDecision) {
    return (await apiClient.patch<ApiResponse<StaffProfile>>(`/academic/staff/${userId}`, input)).data.data;
  },
  async studentProfiles(params: { page: number; page_size: number; search?: string; sort?: string; account_status?: UserStatus; class_id?: string }) {
    return (await apiClient.get<ApiResponse<StudentProfile[]>>('/academic/students', { params })).data;
  },
  async correctStudentName(userId: string, input: CatalogDecision & { full_name: string; gpa?: number | null }) {
    return (await apiClient.patch<ApiResponse<StudentProfile>>(`/academic/students/${userId}`, input)).data.data;
  },
  async editFaculty(id: string, input: CatalogDecision & { code: string; name: string }) {
    return (await apiClient.patch<ApiResponse<AcademicCatalog['faculties'][number]>>(`/academic/faculties/${id}`, input)).data;
  },
  async editProgram(id: string, input: CatalogDecision & { code: string; name: string }) {
    return (await apiClient.patch<ApiResponse<AcademicCatalog['programs'][number]>>(`/academic/programs/${id}`, input)).data;
  },
  async editClass(id: string, input: CatalogDecision & { code: string; cohort: string }) {
    return (await apiClient.patch<ApiResponse<Omit<AcademicCatalog['classes'][number], 'faculty_id'>>>(`/academic/classes/${id}`, input)).data;
  },
  async editTerm(id: string, input: CatalogDecision & { academic_year: string; semester: number; start_date: string; end_date: string }) {
    return (await apiClient.patch<ApiResponse<AcademicCatalog['terms'][number]>>(`/academic/terms/${id}`, input)).data;
  },
  async deleteCatalog(kind: 'faculties' | 'programs' | 'classes' | 'terms', id: string, input: CatalogDecision) {
    return (await apiClient.delete<ApiResponse<{ id: string; deleted: boolean }>>(`/academic/catalog/${kind}/${id}`, { data: input })).data.data;
  },
  async createFaculty(input: { code: string; name: string }) {
    return (await apiClient.post<ApiResponse<AcademicCatalog['faculties'][number]>>('/academic/faculties', input)).data.data;
  },
  async createProgram(input: { faculty_id: string; code: string; name: string }) {
    return (await apiClient.post<ApiResponse<AcademicCatalog['programs'][number]>>('/academic/programs', input)).data.data;
  },
  async createClass(input: { program_id: string; code: string; cohort: string }) {
    return (await apiClient.post<ApiResponse<Omit<AcademicCatalog['classes'][number], 'faculty_id'>>>('/academic/classes', input)).data.data;
  },
  async createTerm(input: { academic_year: string; semester: number; start_date: string; end_date: string }) {
    return (await apiClient.post<ApiResponse<AcademicTerm>>('/academic/terms', input)).data.data;
  },
  async eligibility(offeringId: string, params: { page: number; page_size: number; search?: string; sort?: string; status?: EligibilityStatus }) {
    return (await apiClient.get<ApiResponse<EligibilityCheck[]>>('/academic/eligibility', { params: { offering_id: offeringId, ...params } })).data;
  },
  async importEligibility(input: { offeringId: string; source: string | File; mode: 'PREVIEW' | 'COMMIT'; previewToken?: string }) {
    const form = new FormData();
    form.append('offering_id', input.offeringId);
    form.append('mode', input.mode);
    form.append('file', input.source instanceof File ? input.source : new File([input.source], 'eligibility.csv', { type: 'text/csv' }));
    if (input.previewToken) form.append('preview_token', input.previewToken);
    return (await apiClient.post<ApiResponse<EligibilityPreview>>('/academic/eligibility/import-file', form, { headers: { 'Content-Type': 'multipart/form-data' } })).data.data;
  },
  async reviewEligibility(id: string, input: { expected_status: EligibilityStatus; status: Exclude<EligibilityStatus, 'PENDING'>; reason: string }) {
    return (await apiClient.patch<ApiResponse<EligibilityCheck>>(`/academic/eligibility/${id}/review`, input)).data.data;
  },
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
  async downloadStudentAccountsTemplate() {
    const res = await apiClient.get<Blob>('/academic/student-accounts/template', {
      responseType: 'blob',
    });
    return res.data;
  },
  async importUnifiedStudents(input: { offeringId: string; sourceVerified: boolean; source: string | File; mode: 'PREVIEW' | 'COMMIT'; previewToken?: string }) {
    const form = new FormData();
    form.append('offering_id', input.offeringId);
    form.append('source_verified', String(input.sourceVerified));
    form.append('mode', input.mode);
    form.append('file', input.source instanceof File ? input.source : new File([input.source], 'student_onboarding.csv', { type: 'text/csv' }));
    if (input.previewToken) form.append('preview_token', input.previewToken);
    const res = await apiClient.post<ApiResponse<UnifiedStudentImportResult>>('/academic/student-onboarding/import-file', form, { headers: { 'Content-Type': 'multipart/form-data' } });
    return res.data.data;
  },
  async downloadUnifiedTemplate() {
    const res = await apiClient.get<Blob>('/academic/student-onboarding/template', {
      responseType: 'blob',
    });
    return res.data;
  },
};
