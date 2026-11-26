import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Download, FileSpreadsheet, Upload } from 'lucide-react';
import { adminApi, type AdminBulkImportResult } from '../../features/admin/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useToast } from '../../hooks/use-toast';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function AdminBulkImportPanel({ onClose }: { onClose: () => void }) {
  const { toast } = useToast();
  const cache = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [reason, setReason] = useState('Import danh sách tài khoản và phân quyền theo quyết định của Trường');
  const [preview, setPreview] = useState<AdminBulkImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const downloadTemplate = useMutation({
    mutationFn: () => adminApi.downloadImportTemplate(),
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'admin-users-import-template.xlsx';
      a.click();
      URL.revokeObjectURL(url);
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const previewMutation = useMutation({
    mutationFn: () => {
      if (!file) throw new Error('Vui lòng chọn file .xlsx hoặc .csv');
      return adminApi.importUsersFile(file, reason.trim(), 'PREVIEW');
    },
    onSuccess: (data) => {
      setError(null);
      setPreview(data);
    },
    onError: (err) => {
      setPreview(null);
      setError(extractApiErrorMessage(err));
    },
  });

  const commitMutation = useMutation({
    mutationFn: () => {
      if (!file) throw new Error('Vui lòng chọn file .xlsx hoặc .csv');
      return adminApi.importUsersFile(file, reason.trim(), 'COMMIT');
    },
    onSuccess: (data) => {
      void cache.invalidateQueries({ queryKey: ['admin-users'] });
      toast({
        title: `Đã import thành công ${data.imported_count ?? 0} tài khoản và gửi thư mời kích hoạt`,
        variant: 'success',
      });
      onClose();
    },
    onError: (err) => setError(extractApiErrorMessage(err)),
  });

  const hasInvalid = (preview?.invalid_count ?? 0) > 0;
  const canCommit = Boolean(preview && (preview.valid_count ?? 0) > 0 && !hasInvalid);

  return (
    <Card>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="flex items-center gap-2 font-semibold">
              <FileSpreadsheet className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              Import hàng loạt tài khoản & nhiều vai trò từ Excel / CSV
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Cột <code>roles</code> hỗ trợ nhập nhiều vai trò cách nhau bằng dấu <code>;</code> hoặc <code>,</code> (ví dụ: <code>ADVISOR;REVIEWER;PANEL</code>). Không dùng để import <code>STUDENT</code> hay <code>ENTERPRISE</code>.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            loading={downloadTemplate.isPending}
            onClick={() => downloadTemplate.mutate()}
          >
            <Download className="mr-1.5 h-3.5 w-3.5" />
            Tải file Excel mẫu (.xlsx)
          </Button>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <FormField label="Chọn file Excel (.xlsx) hoặc CSV UTF-8" required>
            <Input
              aria-label="File Excel import tài khoản"
              type="file"
              accept=".xlsx,.csv"
              disabled={previewMutation.isPending || commitMutation.isPending}
              onChange={(e) => {
                const chosen = e.target.files?.[0] ?? null;
                setFile(chosen);
                setPreview(null);
                setError(null);
              }}
            />
          </FormField>

          <FormField label="Lý do cấp tài khoản / quyết định" required>
            <Input
              aria-label="Lý do import tài khoản"
              minLength={5}
              maxLength={2000}
              value={reason}
              disabled={previewMutation.isPending || commitMutation.isPending}
              onChange={(e) => setReason(e.target.value)}
            />
          </FormField>
        </div>

        {error && (
          <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </p>
        )}

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={!file || reason.trim().length < 5 || commitMutation.isPending}
            loading={previewMutation.isPending}
            onClick={() => previewMutation.mutate()}
          >
            <Upload className="mr-1.5 h-3.5 w-3.5" />
            Kiểm tra dữ liệu (Preview)
          </Button>
          {canCommit && (
            <Button
              type="button"
              loading={commitMutation.isPending}
              onClick={() => commitMutation.mutate()}
            >
              Xác nhận Import {preview?.valid_count} tài khoản & Gửi thư mời
            </Button>
          )}
          <Button
            type="button"
            variant="outline"
            disabled={previewMutation.isPending || commitMutation.isPending}
            onClick={onClose}
          >
            Đóng
          </Button>
        </div>

        {preview && (
          <div className="space-y-2">
            <p className="text-xs font-medium text-slate-600 dark:text-slate-300">
              Tổng {preview.total_rows} dòng · Hợp lệ: <span className="text-emerald-600">{preview.valid_count}</span> · Lỗi: <span className="text-rose-600">{preview.invalid_count}</span>
            </p>
            <div className="max-h-72 overflow-auto rounded-lg border border-slate-200 dark:border-slate-700">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 dark:bg-slate-800">
                  <tr>
                    <th className="p-2">Dòng</th>
                    <th className="p-2">Họ tên</th>
                    <th className="p-2">Username</th>
                    <th className="p-2">Email</th>
                    <th className="p-2">Vai trò</th>
                    <th className="p-2">Khoa / Mã CB</th>
                    <th className="p-2">Kết quả</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
                  {preview.rows.map((r) => (
                    <tr key={r.line} className={r.valid ? '' : 'bg-rose-50/70 dark:bg-rose-950/30'}>
                      <td className="p-2 tabular-nums">{r.line}</td>
                      <td className="p-2 font-medium">{r.full_name}</td>
                      <td className="p-2">{r.username}</td>
                      <td className="p-2">{r.email}</td>
                      <td className="p-2">{r.roles.join(', ')}</td>
                      <td className="p-2">{[r.faculty_code, r.staff_code].filter(Boolean).join(' · ') || '—'}</td>
                      <td className="p-2">
                        {r.valid ? (
                          <span className="font-medium text-emerald-700 dark:text-emerald-300">Hợp lệ</span>
                        ) : (
                          <span className="text-rose-700 dark:text-rose-300">{r.errors.join('; ')}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
