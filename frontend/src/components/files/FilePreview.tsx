import React, { useEffect, useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { Eye, FileText, Download, X } from 'lucide-react';
import { filesApi } from '../../features/files/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { Button } from '../ui/button';
import { formatFileSize } from '../../lib/format';

export interface FilePreviewProps {
  fileId?: string;
  fileName: string;
  sizeBytes?: number;
  mimeType?: string;
  previewUrl?: string;
  subtitle?: string;
  watermarkText?: string;
}

export function FilePreview({
  fileId,
  fileName,
  sizeBytes,
  mimeType,
  subtitle,
  watermarkText,
}: FilePreviewProps) {
  const [open, setOpen] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);
  const isImage = mimeType?.startsWith('image/') || /\.(png|jpe?g|webp)$/i.test(fileName);
  const isPdf = mimeType === 'application/pdf' || /\.pdf$/i.test(fileName);

  const load = async (download: boolean) => {
    if (!fileId || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      const blob = await filesApi.bytes(fileId);
      const url = URL.createObjectURL(blob);
      if (download) {
        const a = document.createElement('a');
        a.href = url;
        a.download = fileName;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } else { setPreviewUrl(url); setOpen(true); }
    } catch (err) { setError(extractApiErrorMessage(err)); }
    finally { setBusy(false); }
  };

  return (
    <>
      <div className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 px-3 py-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="rounded-lg bg-indigo-50 dark:bg-indigo-950/60 p-1.5 text-indigo-600 dark:text-indigo-400 shrink-0">
            <FileText className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-100">
              {fileName}
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
              {sizeBytes ? formatFileSize(sizeBytes) : 'Chưa có thông tin dung lượng'}
              {subtitle ? ` · ${subtitle}` : ''}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <Button variant="ghost" size="sm" disabled={!fileId || busy} onClick={() => void load(false)}>
            <Eye className="h-3.5 w-3.5" aria-hidden="true" />
            Xem
          </Button>
          <Button variant="outline" size="sm" disabled={!fileId || busy} onClick={() => void load(true)}>
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Tải
          </Button>
        </div>
      </div>
      {!fileId && <p className="text-xs text-slate-500">Hồ sơ này chưa có file đã lưu để xem hoặc tải.</p>}
      {error && <p role="alert" className="text-xs text-rose-600">{error}</p>}

      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-[2px]" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex h-[82vh] w-[92vw] max-w-3xl -translate-x-1/2 -translate-y-1/2 flex-col rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl focus:outline-none">
            <div className="flex items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 px-5 py-3.5">
              <div className="min-w-0">
                <Dialog.Title className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Xem trước: {fileName}
                </Dialog.Title>
                <Dialog.Description className="text-xs text-slate-500 dark:text-slate-400">
                  Nội dung được tải qua liên kết có thời hạn và kiểm tra quyền từ máy chủ.
                </Dialog.Description>
              </div>
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" disabled={busy} onClick={() => void load(true)}>
                  <Download className="h-3.5 w-3.5" />
                  Tải xuống
                </Button>
                <Dialog.Close asChild>
                  <button
                    type="button"
                    aria-label="Đóng xem trước"
                    className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </Dialog.Close>
              </div>
            </div>

            <div className="relative flex-1 overflow-auto bg-slate-100 dark:bg-slate-950 p-6 flex items-center justify-center">
              {previewUrl && isImage ? (
                <img
                  src={previewUrl}
                  alt={fileName}
                  className="max-h-full max-w-full rounded-lg border border-slate-200 dark:border-slate-800 object-contain"
                />
              ) : previewUrl && isPdf ? (
                <iframe
                  title={fileName}
                  src={previewUrl}
                  className="h-full w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white"
                />
              ) : (
                <div className="max-w-lg w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center shadow-sm">
                  <div className="mx-auto mb-3 inline-flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-400">
                    <FileText className="h-6 w-6" />
                  </div>
                  <h4 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    {fileName}
                  </h4>
                  <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
                    Định dạng này không hỗ trợ xem trực tiếp. Chọn Tải xuống để nhận nội dung file đã lưu.
                  </p>
                  {watermarkText && (
                    <p className="mt-4 text-[11px] text-slate-400 uppercase tracking-widest">
                      {watermarkText}
                    </p>
                  )}
                </div>
              )}
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
