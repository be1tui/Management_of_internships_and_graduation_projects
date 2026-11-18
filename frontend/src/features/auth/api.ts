import { apiClient } from '../../lib/api-client';
import type { ApiResponse, AuthSession, MePayload, UserSettings } from '../../types';

export const authApi = {
  async confirmEmailChange(token: string) {
    const res = await apiClient.post<ApiResponse<{ message: string }>>('/auth/confirm-email-change', { token });
    return res.data.data;
  },

  async login(payload: { identifier: string; password: string }) {
    const res = await apiClient.post<
      ApiResponse<{ access_token: string; token_type: string; expires_in: number }>
    >('/auth/login', payload);
    return res.data.data;
  },

  async refresh() {
    const res = await apiClient.post<
      ApiResponse<{ access_token: string; token_type: string; expires_in: number }>
    >('/auth/refresh');
    return res.data.data;
  },

  async logout() {
    await apiClient.post('/auth/logout');
  },

  async logoutAll() {
    await apiClient.post('/auth/logout-all');
  },

  async forgotPassword(identifier: string) {
    const res = await apiClient.post<ApiResponse<{ message: string }>>('/auth/forgot-password', {
      identifier,
    });
    return res.data.data;
  },

  async resetPassword(payload: { token: string; new_password: string; confirm_password: string }) {
    const res = await apiClient.post<ApiResponse<{ message: string }>>(
      '/auth/reset-password',
      payload,
    );
    return res.data.data;
  },

  async acceptInvitation(payload: { token: string; new_password: string }) {
    const res = await apiClient.post<ApiResponse<{ activated: boolean; message: string }>>(
      '/auth/accept-invitation',
      payload,
    );
    return res.data.data;
  },

  async getMe() {
    const res = await apiClient.get<ApiResponse<MePayload>>('/me');
    return res.data.data;
  },

  async updateMe(payload: {
    phone?: string;
    alternate_email?: string;
    contact_address?: string;
    bio?: string;
    skills?: string;
  }) {
    const res = await apiClient.patch<ApiResponse<MePayload>>('/me', payload);
    return res.data.data;
  },

  async requestEmailChange(new_email: string) {
    const res = await apiClient.post<ApiResponse<{ message: string }>>('/me/request-email-change', {
      new_email,
    });
    return res.data.data;
  },

  async changePassword(payload: { current_password: string; new_password: string }) {
    const res = await apiClient.post<ApiResponse<{ message: string }>>('/me/change-password', payload);
    return res.data.data;
  },

  async getSessions() {
    const res = await apiClient.get<ApiResponse<AuthSession[]>>('/me/sessions');
    return res.data.data;
  },

  async revokeSession(sessionId: string) {
    await apiClient.delete(`/me/sessions/${sessionId}`);
  },

  async getSettings() {
    const res = await apiClient.get<ApiResponse<UserSettings>>('/me/settings');
    return res.data.data;
  },

  async updateSettings(payload: Partial<UserSettings>) {
    const res = await apiClient.patch<ApiResponse<UserSettings>>('/me/settings', payload);
    return res.data.data;
  },
};
