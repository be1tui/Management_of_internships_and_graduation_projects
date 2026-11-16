import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FileSpreadsheet, Upload } from 'lucide-react';
import { gradesApi } from '../../features/grades/api';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

import { extractApiErrorMessage } from '../../lib/api-client';
import { StudentAccountsImportPanel } from './StudentAccountsImportPanel';
import { EligibilityPanel } from './EligibilityPanel';
import { StudentProfilesPanel } from './StudentProfilesPanel';
import { StaffProfilesPanel } from './StaffProfilesPanel';
import { UnifiedStudentImportPanel } from './UnifiedStudentImportPanel';

export function TrainingImportPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [importKind, setImportKind] = useState<'UNIFIED' | 'ENROLLMENTS' | 'ACCOUNTS' | 'ELIGIBILITY' | 'PROFILES' | 'STAFF'>('UNIFIED');
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [rawCsv, setRawCsv] = useState('');
  const [offeringId, setOfferingId] = useState('');
  const [previewToken, setPreviewToken] = useState<string | undefined>();
  const [parsedRows, setParsedRows] = useState<Array<{index: number; student_code: string; full_name: string | null; class_code: string | null; valid: boolean; errors: string[]}>>([]);
  const { data: academic } = useQuery({ queryKey: ['academic-offerings'], queryFn: () => gradesApi.getAcademicOfferings() });
  const validRows = parsedRows.filter(r => r.valid);
  const previewMutation = useMutation({
    mutationFn: () => gradesApi.importEnrollmentCsv(offeringId, selectedFile ?? rawCsv, 'PREVIEW'),
    onSuccess: (res) => {
      setParsedRows((res.rows ?? []).map(r => ({ ...r, index: r.line, valid: r.errors.length === 0 })));
      setPreviewToken(res.preview_token ?? undefined);
      setStep(2);
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });
  const importMutation = useMutation({
    mutationFn: () => gradesApi.importEnrollmentCsv(offeringId, selectedFile ?? rawCsv, 'COMMIT', previewToken),
    onSuccess: (res) => {
      toast({
        title: `Import thành công ${res.imported_count} sinh viên`,
        variant: 'success',
      });
      setStep(3);
      void queryClient.invalidateQueries({ queryKey: ['academic-enrollments'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.name.toLowerCase().endsWith('.xlsx')) { setSelectedFile(file); setRawCsv(''); return; }
    setSelectedFile(null);
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setRawCsv(reader.result);
      }
    };
    reader.readAsText(file);
  };

  const kindSelector = <FormField label="Loại danh sách"><Select aria-label="Loại danh sách" value={importKind} onChange={(event) => setImportKind(event.target.value as typeof importKind)}><option value="UNIFIED">Import sinh viên trọn gói (1 file duy nhất)</option><option value="PROFILES">Hồ sơ và lời mời sinh viên</option><option value="STAFF">Hồ sơ cán bộ</option><option value="ACCOUNTS">Cấp tài khoản từ danh sách chính thức (lẻ)</option><option value="ELIGIBILITY">Điều kiện tham gia học phần (lẻ)</option><option value="ENROLLMENTS">Ghi danh học phần (lẻ)</option></Select></FormField>;
  if (importKind === 'UNIFIED') return <div className="space-y-6">{kindSelector}<UnifiedStudentImportPanel /></div>;
  if (importKind === 'STAFF') return <div className="space-y-6">{kindSelector}<StaffProfilesPanel /></div>;
  if (importKind === 'PROFILES') return <div className="space-y-6">{kindSelector}<StudentProfilesPanel /></div>;
  if (importKind === 'ELIGIBILITY') return <div className="space-y-6">{kindSelector}<EligibilityPanel /></div>;
  if (importKind === 'ACCOUNTS') return <div className="space-y-6">{kindSelector}<StudentAccountsImportPanel /></div>;

  return (
    <div className="space-y-6">
      {kindSelector}
      <PageHeader
        title="Import danh sách sinh viên (3 bước)"
        description="CSV UTF-8/XLSX: kiểm tra hồ sơ chính thức và eligibility APPROVED/OVERRIDDEN trước khi ghi danh. Không tự tạo sinh viên từ file này."
      />

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h2 className="text-sm font-semibold">Quy trình Import · Bước {step}/3</h2>
          </div>
          <div className="flex items-center gap-1.5 text-xs">
            {[1, 2, 3].map((n) => (
              <span
                key={n}
                className={`rounded px-2 py-0.5 font-medium ${
                  step === n ? 'bg-indigo-600 text-white' : 'bg-slate-100 dark:bg-slate-800 text-slate-500'
                }`}
              >
                Bước {n}
              </span>
            ))}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {step === 1 && <FormField label="Đợt học phần" required><Select aria-label="Đợt học phần ghi danh" value={offeringId} onChange={(e) => setOfferingId(e.target.value)}><option value="">Chọn đợt học phần</option>{academic?.offerings.filter(o => ['OPEN', 'ACTIVE'].includes(o.status)).map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></FormField>}
          {step === 1 && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-slate-600 dark:text-slate-300">
                  Định dạng mỗi dòng: <code>MaSV, Họ và tên, Mã lớp</code>
                </p>
                <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-medium cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800">
                  <Upload className="h-3.5 w-3.5" />
                  Chọn CSV / XLSX
                  <input type="file" accept=".csv,.xlsx" className="hidden" onChange={handleFileUpload} />
                </label>
              </div>
              {selectedFile && <p className="text-xs">Tệp Excel: {selectedFile.name}</p>}
              <Textarea rows={6} value={rawCsv} onChange={(e) => { setSelectedFile(null); setRawCsv(e.target.value); }} />
              <div className="flex justify-end">
                <Button disabled={(!rawCsv.trim() && !selectedFile) || !offeringId} loading={previewMutation.isPending} onClick={() => previewMutation.mutate()}>
                  Kiểm tra và xem trước từ máy chủ
                </Button>
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 dark:bg-slate-950/60 border-b border-slate-200 dark:border-slate-800">
                    <tr>
                      <th className="px-3 py-2">#</th>
                      <th className="px-3 py-2">Mã SV</th>
                      <th className="px-3 py-2">Họ và tên</th>
                      <th className="px-3 py-2">Lớp</th>
                      <th className="px-3 py-2">Kiểm tra</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {parsedRows.map((r) => (
                      <tr key={r.index}>
                        <td className="px-3 py-2 tabular-nums">{r.index}</td>
                        <td className="px-3 py-2 font-mono">{r.student_code}</td>
                        <td className="px-3 py-2 font-medium">{r.full_name}</td>
                        <td className="px-3 py-2">{r.class_code}</td>
                        <td className="px-3 py-2">
                          {r.valid ? (
                            <span className="text-emerald-600 font-medium">Hợp lệ</span>
                          ) : (
                            <span className="text-rose-600 font-medium">{r.errors.join("; ")}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex justify-between">
                <Button variant="outline" onClick={() => setStep(1)}>
                  Quay lại chỉnh sửa
                </Button>
                <Button
                  disabled={!previewToken || validRows.length !== parsedRows.length}
                  loading={importMutation.isPending}
                  onClick={() => importMutation.mutate()}
                >
                  Xác nhận Import {validRows.length} sinh viên
                </Button>
              </div>
            </>
          )}

          {step === 3 && (
            <div className="rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50/70 dark:bg-emerald-950/40 p-5 text-sm space-y-2">
              <p className="font-semibold text-emerald-800 dark:text-emerald-300 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" />
                Đã import danh sách sinh viên vào đợt học phần thành công
              </p>
              <Button variant="outline" size="sm" onClick={() => setStep(1)}>
                Import đợt khác
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
