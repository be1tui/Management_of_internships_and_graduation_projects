import { apiClient } from '../../lib/api-client';
import type { ApiResponse, FileRecord } from '../../types';
import type { UploadCategory } from '../../lib/business-rules';

export const filesApi = {
  async upload(file: File, category: UploadCategory, progress: (value: number) => void) {
    const form = new FormData();
    form.append('file', file);
    form.append('category', category);
    const response = await apiClient.post<ApiResponse<FileRecord>>('/files/upload', form, {
      headers: { 'Content-Type': undefined }, timeout: 150_000,
      onUploadProgress: (event) => { if (event.total) progress(Math.round(event.loaded * 100 / event.total)); },
    });
    return response.data.data;
  },
  async scan(id: string) {
    return (await apiClient.post<ApiResponse<FileRecord>>(`/files/${id}/scan`, undefined, { timeout: 150_000 })).data.data;
  },
  async ticket(id: string) {
    return (await apiClient.get<ApiResponse<{ url: string; expires_at: string; mime_type: string }>>(`/files/${id}/download`)).data.data;
  },
  async bytes(id: string) {
    // Use the freshly issued capability directly; do not send it through auth refresh.
    const ticket = await this.ticket(id);
    const response = await fetch(ticket.url, { credentials: 'same-origin', cache: 'no-store', referrerPolicy: 'no-referrer' });
    if (!response.ok) throw new Error('Không tải được file; liên kết có thể đã hết hạn hoặc phiên đã bị thu hồi.');
    return response.blob();
  },
};
