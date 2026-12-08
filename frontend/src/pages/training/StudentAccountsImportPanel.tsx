import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download } from 'lucide-react';
import { academicApi, type AccountImportResult } from '../../features/academic/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatGpa } from '../../lib/business-rules';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { FormField, Input, Select, Textarea } from '../../components/ui/input';

const SAMPLE_ACCOUNTS_CSV =
  'student_code,full_name,email,username,gpa\n' +
  '00110001,Nguyễn Văn An,an.00110001@sv.datn.edu.vn,sv_00110001,3.45\n' +
  '00110002,Trần Thị Bình,binh.00110002@sv.datn.edu.vn,sv_00110002,2.85\n';

export function StudentAccountsImportPanel() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const catalog = useQuery({ queryKey: ['academic-catalog'], queryFn: () => academicApi.catalog() });
  const [classId, setClassId] = useState('');
  const [reason, setReason] = useState('');
  const [verified, setVerified] = useState(false);
  const [csv, setCsv] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<AccountImportResult | null>(null);
  const [result, setResult] = useState<AccountImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState<string[]>([]);
  const [sendErrors, setSendErrors] = useState<Record<string, string>>({});
  const invalidatePreview = () => { setPreview(null); setError(null); };
  const mutation = useMutation({
    mutationFn: (mode: 'PREVIEW' | 'COMMIT') => academicApi.importStudentAccounts({ classId, reason, sourceVerified: verified, source: file ?? csv, mode, previewToken: preview?.preview_token ?? undefined }),
    onSuccess: (data, mode) => {
      setError(null);
      if (mode === 'PREVIEW') setPreview(data);
      else {
        setResult(data);
        toast({ title: `Đã tạo ${data.imported_count} tài khoản, giữ nguyên ${data.skipped_count ?? 0} hồ sơ đã có`, description: 'Chưa gửi lời mời kích hoạt.', variant: 'success' });
        void queryClient.invalidateQueries({ queryKey: ['admin-users'] });
        void queryClient.invalidateQueries({ queryKey: ['academic-students'] });
      }
    },
    onError: (err) => { setError(extractApiErrorMessage(err)); },
  });
  const sendInvitations = async () => {
    setSending(true);
    try {
      for (const id of result?.created_user_ids ?? []) {
        if (sent.includes(id)) continue;
        try {
          const response = await academicApi.sendStudentInvitation(id);
          if (!response.sent) throw new Error('Máy chủ chưa xác nhận gửi lời mời.');
          setSent(previous => [...previous, id]);
          setSendErrors(previous => { const next = { ...previous }; delete next[id]; return next; });
        } catch (err) {
          setSendErrors(previous => ({ ...previous, [id]: extractApiErrorMessage(err) }));
        }
      }
    } finally { setSending(false); }
  };
  const downloadCsvTemplate = () => {
    const blob = new Blob(['\uFEFF' + SAMPLE_ACCOUNTS_CSV], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'mau_tai_khoan_sinh_vien.csv';
    link.click();
    URL.revokeObjectURL(url);
  };
  const downloadExcelTemplate = useMutation({
    mutationFn: () => academicApi.downloadStudentAccountsTemplate(),
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'mau_tai_khoan_sinh_vien.xlsx';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });
  const busy = mutation.isPending || sending;
  const created = result?.created_user_ids ?? [];
  return (
    <div className="space-y-6">
      <PageHeader
        title="Cấp tài khoản sinh viên từ danh sách chính thức"
        description="Kiểm tra CSV/XLSX trước khi nhập hồ sơ INVITED (có thể kèm cột gpa thang 4.0). Việc gửi lời mời và xác minh email diễn ra riêng; không tự ghi danh hoặc phê duyệt eligibility."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" size="sm" onClick={downloadCsvTemplate}>
              <Download className="h-4 w-4" />
              Tải file CSV mẫu
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              loading={downloadExcelTemplate.isPending}
              onClick={() => downloadExcelTemplate.mutate()}
            >
              <Download className="h-4 w-4" />
              Tải file Excel mẫu (.xlsx)
            </Button>
          </div>
        }
      />
      <Card>
        <CardHeader><h2 className="text-sm font-semibold">{result ? 'Kết quả nhập hồ sơ' : preview ? 'Đối chiếu trước khi ghi dữ liệu' : 'Danh sách đã được kiểm chứng'}</h2></CardHeader>
        <CardContent className="space-y-4">
          {catalog.isLoading && <p role="status" className="text-sm text-slate-500">Đang tải danh mục lớp...</p>}
          {catalog.isError && <p role="alert" className="text-sm text-rose-600">{extractApiErrorMessage(catalog.error)}</p>}
          {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
          {!result && <fieldset disabled={busy} className="space-y-4">
            <FormField label="Lớp theo hồ sơ chính thức" required>
              <Select aria-label="Lớp theo hồ sơ chính thức" value={classId} onChange={event => { setClassId(event.target.value); invalidatePreview(); }}>
                <option value="">Chọn lớp</option>
                {catalog.data?.classes?.map(cls => <option key={cls.id} value={cls.id}>{cls.code} · {cls.cohort}</option>)}
              </Select>
            </FormField>
            {catalog.data?.classes?.length === 0 && <p className="text-xs text-slate-500">Chưa có lớp trong phạm vi được cấp. Cần tạo danh mục học vụ trước khi nhập hồ sơ.</p>}
            <FormField label="Nguồn danh sách / lý do nhập" required><Input aria-label="Nguồn danh sách / lý do nhập" value={reason} onChange={event => { setReason(event.target.value); invalidatePreview(); }} /></FormField>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={verified} onChange={event => { setVerified(event.target.checked); invalidatePreview(); }} />Tôi đã đối chiếu danh sách với hồ sơ chính thức của nhà trường</label>
            <p className="text-xs text-slate-500">CSV UTF-8 hoặc XLSX, tối đa 500 hồ sơ/2 MB. Header: <code>student_code,full_name,email,username,gpa</code> (cột <code>gpa</code> thang 4.0 là tùy chọn; file 4 cột cũ vẫn hợp lệ). Mã SV phải là text để giữ số 0 đầu; không có mật khẩu trong file.</p>
            <Input aria-label="Tệp danh sách tài khoản" type="file" accept=".csv,.xlsx" onChange={event => { setFile(event.target.files?.[0] ?? null); invalidatePreview(); }} />
            {file && <p className="text-xs">Tệp đã chọn: {file.name}</p>}
            <Textarea aria-label="Nội dung CSV tài khoản" rows={6} value={csv} onChange={event => { setCsv(event.target.value); setFile(null); invalidatePreview(); }} placeholder="student_code,full_name,email,username,gpa" />
            <Button disabled={!classId || reason.trim().length < 5 || !verified || (!file && !csv.trim())} loading={mutation.isPending} onClick={() => mutation.mutate('PREVIEW')}>Kiểm tra hồ sơ từ máy chủ</Button>
          </fieldset>}
          {preview && !result && <>
            <p className="text-sm">{preview.rows?.length ?? 0} hồ sơ · {preview.error_count} dòng có lỗi · chưa ghi tài khoản hoặc gửi email.</p>
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800"><table className="w-full text-left text-xs">
              <thead><tr>{['Dòng', 'Mã SV', 'Họ tên', 'Email', 'Tên đăng nhập', 'GPA', 'Đối chiếu'].map(label => <th key={label} className="px-3 py-2">{label}</th>)}</tr></thead>
              <tbody>{preview.rows?.map(row => <tr key={row.line} className="border-t border-slate-100 dark:border-slate-800"><td className="px-3 py-2">{row.line}</td><td className="px-3 py-2">{row.student_code}</td><td className="px-3 py-2">{row.full_name}</td><td className="px-3 py-2">{row.email}</td><td className="px-3 py-2">{row.username}</td><td className="px-3 py-2 tabular-nums">{formatGpa(row.gpa)}</td><td className="px-3 py-2">{row.errors.length ? row.errors.join('; ') : row.action === 'CREATE' ? 'Sẽ tạo hồ sơ INVITED' : 'Đã tồn tại, giữ nguyên'}</td></tr>)}</tbody>
            </table></div>
            <Button disabled={!preview.preview_token || preview.error_count > 0 || busy} loading={mutation.isPending} onClick={() => mutation.mutate('COMMIT')}>Xác nhận nhập tài khoản chính thức</Button>
          </>}
          {result && <div className="space-y-3">
            <p role="status" className="text-sm">Đã tạo {result.imported_count} tài khoản INVITED; giữ nguyên {result.skipped_count ?? 0} hồ sơ đã có. Không phát sinh enrollment hoặc quyết định đủ điều kiện.</p>
            <p className="text-sm">Lời mời được SMTP xác nhận: {sent.length}/{created.length}. {sent.length === 0 ? 'Chưa gửi lời mời.' : ''}</p>
            {Object.entries(sendErrors).map(([id, message]) => <p key={id} role="alert" className="text-xs text-rose-600">Chưa xác nhận gửi cho tài khoản {id}: {message}</p>)}
            {created.length > 0 && <Button disabled={sending || sent.length === created.length} loading={sending} onClick={() => void sendInvitations()}>Gửi lời mời cho tài khoản vừa tạo</Button>}
            <Button variant="outline" disabled={sending} onClick={() => { setResult(null); setPreview(null); setSent([]); setSendErrors({}); setFile(null); setCsv(''); }}>Nhập danh sách khác</Button>
          </div>}
        </CardContent>
      </Card>
    </div>
  );
}
