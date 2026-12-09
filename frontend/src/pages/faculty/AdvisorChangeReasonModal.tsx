import React, { useEffect, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { AlertCircle, ArrowRight, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { MIN_CHANGE_REASON_LENGTH, isValidChangeReason } from './advisor-view-utils';

export type ChangeReasonMode =
  | 'REASSIGN_SINGLE'
  | 'UNASSIGN_SINGLE'
  | 'REASSIGN_BULK'
  | 'ROLLBACK_OFFERING';

export interface AdvisorChangeReasonModalProps {
  open: boolean;
  mode: ChangeReasonMode;
  studentLabel: string;
  fromAdvisorLabel?: string;
  toAdvisorLabel?: string;
  warningNote?: string;
  affectedCount?: number;
  loading?: boolean;
  onCancel: () => void;
  onConfirm: (reason: string) => void;
}

const QUICK_REASONS = [
  'Hoàn tác phân công để chia lại GVHD cho đợt học phần',
  'Điều chỉnh theo đúng định hướng chuyên môn đề tài',
  'Cân đối lại số lượng sinh viên hướng dẫn trong Khoa',
  'Giảng viên bận công tác / nghỉ phép dài hạn',
  'Theo đề xuất thống nhất giữa Khoa và giảng viên',
];

export function AdvisorChangeReasonModal({
  open,
  mode,
  studentLabel,
  fromAdvisorLabel,
  toAdvisorLabel,
  warningNote,
  affectedCount = 1,
  loading = false,
  onCancel,
  onConfirm,
}: AdvisorChangeReasonModalProps) {
  const [reason, setReason] = useState('');

  useEffect(() => {
    if (open) {
      setReason('');
    }
  }, [open]);

  const valid = isValidChangeReason(reason);
  const title =
    mode === 'UNASSIGN_SINGLE'
      ? 'Xác nhận gỡ phân công GVHD'
      : mode === 'ROLLBACK_OFFERING'
        ? `Hoàn tác phân công GVHD (${affectedCount} sinh viên)`
        : mode === 'REASSIGN_BULK'
          ? `Xác nhận đổi GVHD hàng loạt (${affectedCount} sinh viên)`
          : 'Xác nhận đổi Giảng viên hướng dẫn';

  return (
    <Dialog.Root open={open} onOpenChange={(next) => !next && !loading && onCancel()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/40 backdrop-blur-[1px]" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[94vw] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-2xl focus:outline-none space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <Dialog.Title className="text-base font-semibold text-slate-900 dark:text-slate-100">
                {title}
              </Dialog.Title>
              <Dialog.Description className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {studentLabel}
              </Dialog.Description>
            </div>
            <button
              type="button"
              disabled={loading}
              onClick={onCancel}
              aria-label="Đóng hộp thoại nhập lý do"
              className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-3 text-xs space-y-1.5">
            <div className="flex flex-wrap items-center gap-2 font-medium text-slate-800 dark:text-slate-200">
              <span>{fromAdvisorLabel || 'GVHD hiện tại'}</span>
              <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
              <span
                className={
                  mode === 'UNASSIGN_SINGLE' || mode === 'ROLLBACK_OFFERING'
                    ? 'text-rose-600 dark:text-rose-400'
                    : 'text-indigo-600 dark:text-indigo-400'
                }
              >
                {mode === 'UNASSIGN_SINGLE'
                  ? 'Gỡ phân công'
                  : mode === 'ROLLBACK_OFFERING'
                    ? 'Đưa về trạng thái Chưa có GVHD'
                    : toAdvisorLabel || 'GVHD mới'}
              </span>
            </div>
            <p className="text-slate-500 dark:text-slate-400 flex items-start gap-1.5">
              <AlertCircle className="h-3.5 w-3.5 mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
              <span>
                Thao tác này sẽ ghi vào nhật ký kiểm toán và tự động gửi thông báo tới{' '}
                <strong>GVHD cũ</strong>, sinh viên và GVHD mới (nếu có).
              </span>
            </p>
            {warningNote && (
              <p className="rounded-md border border-amber-200 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 px-2.5 py-1.5 text-amber-800 dark:text-amber-300">
                {warningNote}
              </p>
            )}
          </div>

          <div className="space-y-2">
            <p className="text-[11px] font-medium text-slate-500">Gợi ý lý do nhanh:</p>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_REASONS.map((qr) => (
                <button
                  key={qr}
                  type="button"
                  onClick={() => setReason(qr)}
                  className="rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-[11px] text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer text-left"
                >
                  {qr}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <label
                htmlFor="advisor-change-reason-input"
                className="font-medium text-slate-800 dark:text-slate-200"
              >
                Lý do đổi / gỡ GVHD <span className="text-rose-500">*</span>
              </label>
              <span
                className={`tabular-nums text-[11px] ${
                  valid ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400'
                }`}
              >
                {reason.trim().length}/{MIN_CHANGE_REASON_LENGTH}+ ký tự
              </span>
            </div>
            <textarea
              id="advisor-change-reason-input"
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Nhập rõ lý do điều chỉnh hoặc gỡ phân công GVHD (tối thiểu 5 ký tự)..."
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-1">
            <Button type="button" variant="outline" size="sm" disabled={loading} onClick={onCancel}>
              Hủy
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={!valid}
              loading={loading}
              onClick={() => onConfirm(reason.trim())}
            >
              {mode === 'ROLLBACK_OFFERING'
                ? 'Xác nhận hoàn tác'
                : 'Xác nhận lưu & gửi thông báo'}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
