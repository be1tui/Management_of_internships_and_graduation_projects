import { apiClient } from '../../lib/api-client';
import type { ApiResponse, AuditLog, ListQueryParams, User, UserRoleAssignment, UserStatus } from '../../types';
import type { RoleCatalog, RoleDecision, RoleInput, UserRoles } from './access-types';

export interface AdminUserRow extends User {
  roles: UserRoleAssignment[];
}

export interface SystemHealthPayload {
  services: Array<{
    name: string;
    status: string;
    uptime?: string;
    latency_ms?: number;
    connections?: string;
    usage?: string;
    last_run?: string;
    jobs_ok?: number;
  }>;
  backups: Array<{
    id: string;
    type: string;
    created_at: string;
    size: string;
    verified: boolean;
  }>;
}

export interface AdminBulkImportRow {
  line: number;
  username: string;
  email?: string;
  full_name: string;
  roles: string[];
  faculty_code?: string | null;
  offering_code?: string | null;
  staff_code?: string | null;
  title?: string | null;
  valid: boolean;
  errors: string[];
}

export interface AdminBulkImportResult {
  mode: 'PREVIEW' | 'COMMIT';
  total_rows?: number;
  valid_count?: number;
  invalid_count?: number;
  imported_count?: number;
  rows: AdminBulkImportRow[];
}

export const adminApi = {
  async roleCatalog() {
    return (await apiClient.get<ApiResponse<RoleCatalog>>('/admin/role-catalog')).data.data;
  },
  async userRoles(userId: string) {
    return (await apiClient.get<ApiResponse<UserRoles>>(`/admin/users/${userId}/roles`)).data.data;
  },
  async assignRole(userId: string, input: RoleInput & RoleDecision) {
    return (await apiClient.post<ApiResponse<UserRoles>>(`/admin/users/${userId}/roles`, input)).data.data;
  },
  async changeRolePeriod(userId: string, assignmentId: string, input: RoleDecision & { valid_from: string | null; valid_to: string | null }) {
    return (await apiClient.patch<ApiResponse<UserRoles>>(`/admin/users/${userId}/roles/${assignmentId}`, input)).data.data;
  },
  async revokeRole(userId: string, assignmentId: string, input: RoleDecision) {
    return (await apiClient.delete<ApiResponse<UserRoles>>(`/admin/users/${userId}/roles/${assignmentId}`, { data: input })).data.data;
  },
  async inviteUser(input: {
    username: string;
    email: string;
    full_name?: string;
    phone?: string;
    staff_code?: string;
    faculty_id?: string | null;
    title?: string;
    max_supervisions?: number | null;
    expertise?: string;
    roles: RoleInput[];
    reason: string;
  }) {
    return (await apiClient.post<ApiResponse<AdminUserRow>>('/admin/users/invite', input)).data.data;
  },
  async downloadImportTemplate() {
    const res = await apiClient.get('/admin/users/import-template', { responseType: 'blob' });
    return res.data as Blob;
  },
  async importUsersFile(file: File, reason: string, mode: 'PREVIEW' | 'COMMIT') {
    const form = new FormData();
    form.append('file', file);
    form.append('reason', reason);
    form.append('mode', mode);
    const res = await apiClient.post<ApiResponse<AdminBulkImportResult>>(
      '/admin/users/import-file',
      form,
      { headers: { 'Content-Type': 'multipart/form-data' } },
    );
    return res.data.data;
  },
  async listUsers(params?: ListQueryParams) {
    const res = await apiClient.get<ApiResponse<AdminUserRow[]>>('/admin/users', { params });
    return res.data;
  },

  async changeUserStatus(userId: string, payload: { status: UserStatus; reason: string }) {
    const res = await apiClient.patch<ApiResponse<AdminUserRow>>(
      `/admin/users/${userId}/status`,
      payload,
    );
    return res.data.data;
  },

  async resendInvite(userId: string) {
    const res = await apiClient.post<ApiResponse<{ sent: boolean; message: string }>>(
      `/admin/users/${userId}/resend-invite`,
    );
    return res.data.data;
  },

  async listAuditLogs(params?: ListQueryParams) {
    const res = await apiClient.get<ApiResponse<AuditLog[]>>('/admin/audit-logs', {
      params,
    });
    return res.data;
  },

  async getSystemHealth() {
    const res = await apiClient.get<ApiResponse<SystemHealthPayload>>('/admin/system-health');
    return res.data.data;
  },
};
