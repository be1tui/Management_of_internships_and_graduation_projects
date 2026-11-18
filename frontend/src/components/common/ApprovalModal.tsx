import React, { useEffect, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { X } from 'lucide-react';
import { Button } from '../ui/button';
import { FormField, Textarea } from '../ui/input';

export interface ApprovalModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  confirmLabel?: string;
  variant?: 'primary' | 'danger';
  requireReason?: boolean;
  reasonLabel?: string;
  reasonPlaceholder?: string;
  minLength?: number;
  loading?: boolean;
  onSubmit: (reason: string) => void | Promise<void>;
}

export function ApprovalModal({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = 'Xác nhận',
  variant = 'danger',
  requireReason = true,
  reasonLabel = 'Lý do / Ghi chú quyết định',
  reasonPlaceholder = 'Nhập lý do cụ thể (tối thiểu 10 ký tự)...',
  minLength = 10,
  loading = false,
  onSubmit,
}: ApprovalModalProps) {
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setReason('');
      setError(null);
    }
  }, [open]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = reason.trim();
    if (requireReason && trimmed.length < minLength) {
      setError(`Vui lòng nhập lý do tối thiểu ${minLength} ký tự.`);
      return;
    }
    setError(null);
    await onSubmit(trimmed);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50 backdrop-blur-[2px]" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl focus:outline-none">
          <div className="flex items-start justify-between gap-3">
            <div>
              <Dialog.Title className="text-base font-semibold text-slate-900 dark:text-slate-100">
                {title}
              </Dialog.Title>
              {description && (
                <Dialog.Description className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                  {description}
                </Dialog.Description>
              )}
            </div>
            <Dialog.Close asChild>
              <button
                type="button"
                aria-label="Đóng hộp thoại"
                className="rounded-md p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
              >
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          <form onSubmit={handleSubmit} className="mt-4 space-y-4">
            <FormField
              label={reasonLabel}
              required={requireReason}
              error={error ?? undefined}
            >
              <Textarea
                value={reason}
                onChange={(e) => {
                  setReason(e.target.value);
                  if (error) setError(null);
                }}
                placeholder={reasonPlaceholder}
                rows={4}
                autoFocus
              />
            </FormField>

            <div className="flex items-center justify-end gap-2.5 pt-1">
              <Dialog.Close asChild>
                <Button variant="outline" disabled={loading}>
                  Hủy
                </Button>
              </Dialog.Close>
              <Button
                type="submit"
                variant={variant === 'danger' ? 'danger' : 'primary'}
                loading={loading}
              >
                {confirmLabel}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
