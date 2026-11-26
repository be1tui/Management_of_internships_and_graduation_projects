import React, { useRef, useState } from 'react';
import { UploadCloud, FileText, X, AlertCircle } from 'lucide-react';
import { UPLOAD_RULES, validateFileUpload, type UploadCategory } from '../../lib/business-rules';
import { formatFileSize } from '../../lib/format';
import { filesApi } from '../../features/files/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import type { FileRecord } from '../../types';

export interface UploadedFileItem {
  file_id: string;
  name: string;
  size_bytes: number;
  mime_type: string;
  preview_url?: string;
}

export interface FileUploadDropzoneProps {
  category: UploadCategory;
  label?: string;
  multiple?: boolean;
  files: UploadedFileItem[];
  onChange: (files: UploadedFileItem[]) => void;
  helperText?: string;
}

export function FileUploadDropzone({
  category,
  label = 'Tải lên tệp',
  multiple = false,
  files,
  onChange,
  helperText,
}: FileUploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const busyRef = useRef(false);
  const [pending, setPending] = useState<FileRecord | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadingLabel, setUploadingLabel] = useState('');
  const [progress, setProgress] = useState(0);
  const [errors, setErrors] = useState<string[]>([]);

  const rule = UPLOAD_RULES[category];

  const handleSelectedFiles = async (fileList: FileList | null) => {
    if (busyRef.current || !fileList || fileList.length === 0) return;
    setErrors([]);
    const chosen = multiple ? Array.from(fileList) : [fileList[0]];
    const nextUploaded: UploadedFileItem[] = [];
    const batchErrors: string[] = [];
    const validFiles: File[] = [];

    for (const f of chosen) {
      const check = validateFileUpload(f.name, f.type, f.size, category);
      if (!check.valid) {
        batchErrors.push(`${f.name}: ${check.reason}`);
        if (!multiple) {
          setErrors(batchErrors);
          return;
        }
      } else {
        validFiles.push(f);
      }
    }

    if (validFiles.length === 0) {
      setErrors(batchErrors);
      return;
    }

    setUploading(true);
    busyRef.current = true;
    setPending(null);
    if (!multiple) onChange([]);
    setProgress(0);
    try {
      const concurrency = multiple && validFiles.length > 1 ? 3 : 1;
      let cursor = 0;
      let completed = 0;
      const runWorker = async () => {
        while (cursor < validFiles.length) {
          const idx = cursor;
          cursor += 1;
          const f = validFiles[idx];
          setUploadingLabel(
            multiple && validFiles.length > 1
              ? `(${completed + 1}/${validFiles.length}) ${f.name}`
              : f.name,
          );
          try {
            const record = await filesApi.upload(f, category, (pct) => {
              if (!multiple || validFiles.length === 1) setProgress(pct);
            });
            if (record.status !== 'READY' || !record.scanned_at) {
              if (!multiple) setPending(record);
              throw new Error(`Trạng thái ${record.status}. Chưa được phép sử dụng.`);
            }
            nextUploaded.push({
              file_id: record.id,
              name: record.original_name,
              size_bytes: record.size_bytes,
              mime_type: record.mime_type,
            });
            onChange(multiple ? [...files, ...nextUploaded] : [...nextUploaded]);
          } catch (err) {
            batchErrors.push(
              `${f.name}: ${extractApiErrorMessage(err, 'Tải tệp lên thất bại. Vui lòng thử lại.')}`,
            );
            if (!multiple) break;
          } finally {
            completed += 1;
            if (multiple && validFiles.length > 1) {
              setProgress(Math.round((completed / validFiles.length) * 100));
            }
          }
        }
      };
      await Promise.all(Array.from({ length: Math.min(concurrency, validFiles.length) }, runWorker));
      setProgress(100);
      if (nextUploaded.length > 0) {
        onChange(multiple ? [...files, ...nextUploaded] : nextUploaded);
      }
      if (batchErrors.length > 0) {
        setErrors(batchErrors);
      }
    } finally {
      setUploading(false);
      setUploadingLabel('');
      busyRef.current = false;
      setProgress(0);
      if (inputRef.current) inputRef.current.value = '';
    }
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium text-slate-700 dark:text-slate-200">{label}</span>
        <span className="text-xs text-slate-500 dark:text-slate-400">{rule.label}</span>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          void handleSelectedFiles(e.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
        role="button"
        aria-label={label}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        className={`flex flex-col items-center justify-center rounded-xl border border-dashed px-4 py-6 text-center transition-colors cursor-pointer ${
          dragOver
            ? 'border-indigo-500 bg-indigo-50/70 dark:bg-indigo-950/40'
            : 'border-slate-300 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-950/40 hover:border-indigo-400'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          disabled={uploading}
          className="hidden"
          multiple={multiple}
          accept={rule.extensions.join(',')}
          onChange={(e) => void handleSelectedFiles(e.target.files)}
        />
        <UploadCloud className="h-7 w-7 text-indigo-500 mb-2" aria-hidden="true" />
        <p className="text-sm font-medium text-slate-700 dark:text-slate-200">
          Kéo thả tệp vào đây hoặc nhấn để chọn
        </p>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {helperText || `Định dạng hỗ trợ: ${rule.label}`}
        </p>
      </div>

      {uploading && (
        <div className="space-y-1">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
            <div
              className="h-full bg-indigo-600 transition-all duration-200"
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {progress < 100
              ? `Đang tải lên ${uploadingLabel ? `${uploadingLabel} ` : ''}... ${progress}%`
              : `Đã gửi ${uploadingLabel || 'tệp'}, đang kiểm tra và quét ClamAV...`}
          </p>
        </div>
      )}

      {errors.length > 0 && (
        <div
          role="alert"
          className="space-y-1 rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300"
        >
          {errors.map((msg, idx) => (
            <p key={`${idx}-${msg}`} className="flex items-start gap-1.5">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{msg}</span>
            </p>
          ))}
        </div>
      )}
      {pending?.status === 'FAILED' && (
        <button type="button" disabled={uploading} className="text-xs text-indigo-600" onClick={async () => {
          if (busyRef.current) return;
          busyRef.current = true;
          setUploading(true);
          setErrors([]);
          try {
            const record = await filesApi.scan(pending.id);
            setPending(record);
            if (record.status !== 'READY' || !record.scanned_at) throw new Error(`Kết quả quét: ${record.status}. File vẫn bị chặn.`);
            const item = { file_id: record.id, name: record.original_name, size_bytes: record.size_bytes, mime_type: record.mime_type };
            onChange(multiple ? [...files, item] : [item]);
            setPending(null);
          } catch (err) { setErrors([extractApiErrorMessage(err)]); }
          finally { busyRef.current = false; setUploading(false); }
        }}>Thử quét lại file đã lưu</button>
      )}

      {files.length > 0 && (
        <ul className="space-y-1.5">
          {files.map((item) => (
            <li
              key={item.file_id}
              className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
            >
              <div className="flex items-center gap-2 min-w-0">
                <FileText className="h-4 w-4 text-indigo-600 dark:text-indigo-400 shrink-0" />
                <span className="truncate font-medium text-slate-800 dark:text-slate-200">
                  {item.name}
                </span>
                <span className="text-slate-400 tabular-nums shrink-0">
                  ({formatFileSize(item.size_bytes)})
                </span>
              </div>
              <button
                type="button"
                disabled={uploading}
                aria-label={`Xóa tệp ${item.name}`}
                onClick={() => onChange(files.filter((f) => f.file_id !== item.file_id))}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-rose-600"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
