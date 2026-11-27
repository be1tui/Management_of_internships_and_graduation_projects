import axios, { type AxiosError, type AxiosRequestConfig } from 'axios';
import type { ApiErrorPayload } from '../types';
import { queryClient } from './query-client';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || '/api/v1';

// Runtime luôn dùng API thật; legacy mock không được import từ entry point.
export const USE_MOCK = false;

/**
 * Access token chỉ lưu trong BỘ NHỚ (in-memory), tuyệt đối KHÔNG lưu trong localStorage/sessionStorage.
 * Refresh token được server đặt trong cookie HttpOnly (withCredentials: true).
 */
let memoryAccessToken: string | null = null;
let onUnauthorizedCallback: (() => void) | null = null;
let refreshPromise: Promise<string | null> | null = null;

export function setAccessToken(token: string | null) {
  memoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return memoryAccessToken;
}

export function registerUnauthorizedHandler(cb: () => void) {
  onUnauthorizedCallback = cb;
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
    'X-DATN-CSRF': '1',
  },
  timeout: 15_000,
});

apiClient.interceptors.request.use((config) => {
  config.headers = config.headers ?? {};
  if (config.data instanceof FormData) {
    delete config.headers['Content-Type'];
  }
  if (memoryAccessToken) {
    config.headers.Authorization = `Bearer ${memoryAccessToken}`;
  }
  return config;
});

interface RetryableConfig extends AxiosRequestConfig {
  _retry?: boolean;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiErrorPayload>) => {
    const originalRequest = error.config as RetryableConfig | undefined;
    const status = error.response?.status;
    const url = originalRequest?.url ?? '';

    const isAuthEndpoint =
      url.includes('/auth/login') ||
      url.includes('/auth/refresh') ||
      url.includes('/auth/forgot-password') ||
      url.includes('/auth/reset-password') ||
      url.includes('/auth/accept-invitation');

    // Gặp 401 trên route bảo vệ: thử refresh ĐÚNG 1 LẦN; thất bại thì xóa cache và về /login
    if (status === 401 && originalRequest && !originalRequest._retry && !isAuthEndpoint) {
      originalRequest._retry = true;

      try {
        if (!refreshPromise) {
          refreshPromise = apiClient
            .post<{ data: { access_token: string } }>('/auth/refresh')
            .then((res) => {
              const nextToken = res.data?.data?.access_token ?? null;
              setAccessToken(nextToken);
              return nextToken;
            })
            .catch(() => {
              setAccessToken(null);
              return null;
            })
            .finally(() => {
              refreshPromise = null;
            });
        }

        const newToken = await refreshPromise;
        if (newToken) {
          originalRequest.headers = originalRequest.headers ?? {};
          originalRequest.headers.Authorization = `Bearer ${newToken}`;
          return apiClient(originalRequest);
        }
      } catch {
        // handled below
      }

      setAccessToken(null);
      queryClient.clear();
      onUnauthorizedCallback?.();
    }

    return Promise.reject(error);
  },
);

export function extractApiErrorMessage(err: unknown, fallback = 'Đã xảy ra lỗi. Vui lòng thử lại.'): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as ApiErrorPayload | undefined;
    if (data?.error?.message) return data.error.message;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}
