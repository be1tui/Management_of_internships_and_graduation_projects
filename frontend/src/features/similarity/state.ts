import { useRef } from 'react';
import { useAuth } from '../auth/auth-context';
import type { CheckScope, Job, SourceCategory } from './api';

export const CHECK_SCOPE_LABEL: Record<CheckScope, string> = {
  INTERNAL: 'Nội bộ',
  EXTERNAL: 'Nguồn ngoài (Học thuật & Internet)',
  FULL: 'Toàn bộ (Nội bộ + Ngoài)',
};

export const SOURCE_CATEGORY_LABEL: Record<SourceCategory, string> = {
  INTERNAL: 'Nội bộ',
  ACADEMIC: 'Học thuật',
  INTERNET: 'Internet',
};

export const statusLabels: Record<string, string> = {
  NOT_RUN: 'Chưa chạy', QUEUED: 'Đang chờ', RUNNING: 'Đang kiểm tra', SUCCEEDED: 'Đã kiểm tra',
  PARTIAL: 'Kết quả một phần', FAILED: 'Kiểm tra lỗi', CANCELLED: 'Đã hủy',
  STALE: 'Cần kiểm tra lại', FRESH: 'Còn hiệu lực', POLICY_BLOCKED: 'Chưa được phép xử lý',
  PENDING: 'Đang chờ', INDEXING: 'Đang lập chỉ mục', READY: 'Đã lập chỉ mục', REVOKED: 'Đã thu hồi',
  PENDING_REVIEW: 'Chờ kết luận', REVIEWED: 'Đã có kết luận', NEEDS_REVIEW: 'Cần xem lại',
  CLAIMED: 'Đã nhận job', READING: 'Đang đọc tệp', PARSING: 'Đang trích xuất văn bản',
  RETRIEVING: 'Đang tìm đoạn ứng viên', ALIGNING: 'Đang đối chiếu đoạn văn',
  FINALIZING: 'Đang lưu báo cáo',
};

export function useSimilarityScope() {
  const { me, activeRole, sessionRevision } = useAuth();
  return ['similarity', me?.user.id, activeRole, sessionRevision, me?.user.authz_version] as const;
}

export function useRequestKey() {
  const current = useRef<{ payload: string; key: string } | null>(null);
  return {
    key(payload: unknown) {
      const serialized = JSON.stringify(payload);
      if (!current.current || serialized !== current.current.payload) {
        current.current = { payload: serialized, key: crypto.randomUUID() };
      }
      return current.current.key;
    },
    clear() { current.current = null; },
  };
}

export function isBusy(job?: Job | null) {
  return job?.status === 'QUEUED' || job?.status === 'RUNNING';
}

export function interval(updates: number, busy: boolean, errored: boolean) {
  if (!busy || errored) return false;
  return Math.min(1_000 * 2 ** Math.min(updates, 4), 12_000);
}

export function percentage(value?: number | null) {
  return value == null ? 'Chưa tính được' : new Intl.NumberFormat('vi-VN', {
    maximumFractionDigits: 2,
  }).format(value) + '%';
}

export function excerptBounds(excerpt: string, start: number, end: number) {
  // Python offsets count Unicode code points. JS string offsets count UTF-16 units.
  const points = Array.from(excerpt);
  return [points.slice(0, start).join(''), points.slice(start, end).join(''), points.slice(end).join('')];
}
