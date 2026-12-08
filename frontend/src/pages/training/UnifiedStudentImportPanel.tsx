import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Download, FileSpreadsheet, Mail, Upload } from 'lucide-react';
import { academicApi, type UnifiedStudentImportResult } from '../../features/academic/api';
import { gradesApi } from '../../features/grades/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatGpa } from '../../lib/business-rules';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { FormField, Input, Select, Textarea } from '../../components/ui/input';

const SAMPLE_CSV =
  'student_code,full_name,email,username,class_code,eligible_status,reason,gpa\n' +
  '00110001,Nguyễn Văn An,an.00110001@sv.datn.edu.vn,sv_00110001,D21CNTT01,APPROVED,Đủ điều kiện tham gia đợt,3.45\n' +
  '00110002,Trần Thị Bình,binh.00110002@sv.datn.edu.vn,sv_00110002,D21CNTT01,APPROVED,Đủ điều kiện tham gia đợt,2.85\n';

export function UnifiedStudentImportPanel() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const offeringsQuery = useQuery({
    queryKey: ['academic-offerings'],
    queryFn: () => gradesApi.getAcademicOfferings(),
  });

  const [offeringId, setOfferingId] = useState('');
  const [verified, setVerified] = useState(false);
  const [csv, setCsv] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<UnifiedStudentImportResult | null>(null);
  const [result, setResult] = useState<UnifiedStudentImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState<string[]>([]);
  const [sendErrors, setSendErrors] = useState<Record<string, string>>({});

  const invalidatePreview = () => {
    setPreview(null);
    setError(null);
  };

  const mutation = useMutation({
    mutationFn: (mode: 'PREVIEW' | 'COMMIT') =>
      academicApi.importUnifiedStudents({
        offeringId,
        sourceVerified: verified,
        source: file ?? csv,
        mode,
        previewToken: preview?.preview_token ?? undefined,
      }),
    onSuccess: (data, mode) => {
      setError(null);
      if (mode === 'PREVIEW') {
        setPreview(data);
        return;
      }
      setResult(data);
      toast({
        title: `Đã tạo ${data.imported_count} tài khoản, ghi danh ${data.enrolled_count} sinh viên`,
        description:
          data.created_user_ids.length > 0
            ? 'Bấm nút gửi lời mời bên dưới để gửi email kích hoạt cho tài khoản mới.'
            : undefined,
        variant: 'success',
      });
      for (const key of [
        'admin-users',
        'academic-students',
        'academic-enrollments',
        'academic-eligibility',
      ]) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
    onError: (err) => setError(extractApiErrorMessage(err)),
  });

  const sendInvitations = async () => {
    setSending(true);
    try {
      for (const id of result?.created_user_ids ?? []) {
        if (sent.includes(id)) continue;
        try {
          const response = await academicApi.sendStudentInvitation(id);
          if (!response.sent) throw new Error('Máy chủ chưa xác nhận gửi lời mời.');
          setSent((prev) => [...prev, id]);
          setSendErrors((prev) => {
            const next = { ...prev };
            delete next[id];
            return next;
          });
        } catch (err) {
          setSendErrors((prev) => ({ ...prev, [id]: extractApiErrorMessage(err) }));
        }
      }
    } finally {
      setSending(false);
    }
  };

  const downloadTemplate = () => {
    const blob = new Blob(['\uFEFF' + SAMPLE_CSV], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'mau_import_sinh_vien_1_file.csv';
    link.click();
    URL.revokeObjectURL(url);
  };

  const downloadExcelTemplateMutation = useMutation({
    mutationFn: () => academicApi.downloadUnifiedTemplate(),
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'mau_import_sinh_vien_1_file.xlsx';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const activeOfferings =
    offeringsQuery.data?.offerings.filter((o) => ['OPEN', 'ACTIVE'].includes(o.status)) ?? [];
  const busy = mutation.isPending || sending;
  const created = result?.created_user_ids ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Import sinh viên trọn gói (1 file duy nhất)"
        description="Gộp cả 3 bước: Tạo tài khoản INVITED + Hồ sơ sinh viên (kèm GPA) + Xét điều kiện + Ghi danh vào đợt học phần trong 1 lần kiểm tra và xác nhận."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" onClick={downloadTemplate}>
              <Download className="h-4 w-4" />
              Tải file CSV mẫu
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              loading={downloadExcelTemplateMutation.isPending}
              onClick={() => downloadExcelTemplateMutation.mutate()}
            >
              <Download className="h-4 w-4" />
              Tải file Excel mẫu (.xlsx)
            </Button>
          </div>
        }
      />

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h2 className="text-sm font-semibold">
              {result
                ? 'Kết quả import trọn gói'
                : preview
                  ? 'Kiểm tra 3 lớp trước khi ghi dữ liệu'
                  : 'Chọn đợt học phần và tải lên 1 file CSV/XLSX'}
            </h2>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {offeringsQuery.isLoading && (
            <p role="status" className="text-sm text-slate-500">
              Đang tải danh sách đợt học phần...
            </p>
          )}
          {offeringsQuery.isError && (
            <p role="alert" className="text-sm text-rose-600">
              {extractApiErrorMessage(offeringsQuery.error)}
            </p>
          )}
          {error && (
            <p role="alert" className="text-sm text-rose-600">
              {error}
            </p>
          )}

          {!result && (
            <fieldset disabled={busy} className="space-y-4">
              <FormField label="Đợt học phần" required>
                <Select
                  aria-label="Đợt học phần import trọn gói"
                  value={offeringId}
                  onChange={(e) => {
                    setOfferingId(e.target.value);
                    invalidatePreview();
                  }}
                >
                  <option value="">Chọn đợt học phần (OPEN / ACTIVE)</option>
                  {activeOfferings.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name} · {o.faculty_name}
                    </option>
                  ))}
                </Select>
              </FormField>

              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={verified}
                  onChange={(e) => {
                    setVerified(e.target.checked);
                    invalidatePreview();
                  }}
                />
                Tôi đã đối chiếu danh sách với hồ sơ chính thức của nhà trường
              </label>

              <p className="text-xs text-slate-500">
                CSV UTF-8 hoặc XLSX (tối đa 500 dòng/2 MB). Header:{' '}
                <code>student_code,full_name,email,username,class_code,eligible_status,reason,gpa</code>{' '}
                (cột <code>gpa</code> thang 4.0 từ 0.00–4.00 là tùy chọn; file 7 cột cũ vẫn tương thích,
                không suy điều kiện từ GPA).
              </p>

              <div className="flex flex-wrap items-center gap-3">
                <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-medium cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800">
                  <Upload className="h-3.5 w-3.5" />
                  Chọn file CSV / XLSX
                  <Input
                    aria-label="Tệp import trọn gói"
                    type="file"
                    accept=".csv,.xlsx"
                    className="hidden"
                    onChange={(e) => {
                      setFile(e.target.files?.[0] ?? null);
                      invalidatePreview();
                    }}
                  />
                </label>
                {file && <span className="text-xs font-medium">Đã chọn: {file.name}</span>}
              </div>

              <Textarea
                aria-label="Nội dung CSV trọn gói"
                rows={6}
                value={csv}
                onChange={(e) => {
                  setCsv(e.target.value);
                  setFile(null);
                  invalidatePreview();
                }}
                placeholder={SAMPLE_CSV.trim()}
              />

              <Button
                disabled={!offeringId || !verified || (!file && !csv.trim())}
                loading={mutation.isPending}
                onClick={() => mutation.mutate('PREVIEW')}
              >
                Kiểm tra dữ liệu (Preview)
              </Button>
            </fieldset>
          )}

          {preview && !result && (
            <div className="space-y-3 border-t border-slate-200 dark:border-slate-800 pt-4">
              <p className="text-sm">
                {preview.rows?.length ?? 0} dòng ·{' '}
                <span className={preview.error_count > 0 ? 'text-rose-600 font-semibold' : 'text-emerald-600 font-semibold'}>
                  {preview.error_count} dòng lỗi
                </span>
              </p>
              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 dark:bg-slate-950/60 border-b border-slate-200 dark:border-slate-800">
                    <tr>
                      {['#', 'Mã SV', 'Họ tên', 'Lớp', 'GPA', 'Tài khoản', 'Điều kiện', 'Ghi danh', 'Kiểm tra'].map((h) => (
                        <th key={h} className="px-3 py-2">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows?.map((r) => (
                      <tr key={r.line} className="border-t border-slate-100 dark:border-slate-800">
                        <td className="px-3 py-2 tabular-nums">{r.line}</td>
                        <td className="px-3 py-2 font-mono">{r.student_code}</td>
                        <td className="px-3 py-2">{r.full_name}</td>
                        <td className="px-3 py-2">{r.class_code}</td>
                        <td className="px-3 py-2 tabular-nums">{formatGpa(r.gpa)}</td>
                        <td className="px-3 py-2">
                          {r.account_action === 'CREATE'
                            ? 'Tạo mới INVITED'
                            : r.account_action === 'SKIP_EXISTING'
                              ? 'Giữ tài khoản cũ'
                              : 'Lỗi'}
                        </td>
                        <td className="px-3 py-2">{r.eligible_status}</td>
                        <td className="px-3 py-2">
                          {r.enrollment_action === 'CREATE'
                            ? 'Ghi danh ACTIVE'
                            : r.enrollment_action === 'SKIP_ACTIVE'
                              ? 'Đã ghi danh'
                              : r.enrollment_action === 'ELIGIBILITY_ONLY'
                                ? 'Chưa ghi danh'
                                : 'Lỗi'}
                        </td>
                        <td className="px-3 py-2">
                          {r.errors.length > 0 ? (
                            <span className="text-rose-600 font-medium">{r.errors.join('; ')}</span>
                          ) : (
                            <span className="text-emerald-600 font-medium">Hợp lệ</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Button
                disabled={!preview.preview_token || preview.error_count > 0 || busy}
                loading={mutation.isPending}
                onClick={() => mutation.mutate('COMMIT')}
              >
                Xác nhận Import tất cả
              </Button>
            </div>
          )}

          {result && (
            <div className="space-y-3 rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50/70 dark:bg-emerald-950/40 p-4 text-sm">
              <p className="font-semibold text-emerald-800 dark:text-emerald-300 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" />
                Đã tạo {result.imported_count} tài khoản mới (giữ nguyên {result.skipped_count} tài khoản cũ) và ghi danh {result.enrolled_count} sinh viên vào đợt.
              </p>
              {created.length > 0 && (
                <div className="space-y-2">
                  <p className="text-xs">
                    Đã gửi email kích hoạt: {sent.length}/{created.length}.
                  </p>
                  {Object.entries(sendErrors).map(([id, msg]) => (
                    <p key={id} role="alert" className="text-xs text-rose-600">
                      Lỗi gửi cho {id}: {msg}
                    </p>
                  ))}
                  <Button
                    disabled={sending || sent.length === created.length}
                    loading={sending}
                    onClick={() => void sendInvitations()}
                  >
                    <Mail className="h-4 w-4" />
                    Gửi lời mời kích hoạt cho tài khoản vừa tạo
                  </Button>
                </div>
              )}
              <Button
                variant="outline"
                disabled={sending}
                onClick={() => {
                  setResult(null);
                  setPreview(null);
                  setSent([]);
                  setSendErrors({});
                  setFile(null);
                  setCsv('');
                }}
              >
                Import file khác
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
