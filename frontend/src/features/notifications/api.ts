import { apiClient } from '../../lib/api-client';
import type { ApiResponse, AppNotification, UserRole } from '../../types';

export const notificationsApi = {
  async list() {
    const res = await apiClient.get<ApiResponse<AppNotification[]>>('/notifications');
    return res.data.data;
  },

  async markAsRead(id: string) {
    const res = await apiClient.patch<ApiResponse<AppNotification>>(`/notifications/${id}/read`);
    return res.data.data;
  },

  async getDashboard<T = Record<string, unknown>>(role: UserRole) {
    const res = await apiClient.get<ApiResponse<T>>(`/dashboard/${role.toLowerCase()}`);
    return res.data.data;
  },
};
