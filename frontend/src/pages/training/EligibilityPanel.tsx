import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { academicApi, type EligibilityCheck, type EligibilityPreview, type EligibilityStatus } from '../../features/academic/api';
import { gradesApi } from '../../features/grades/api';
import { useServerTable } from '../../hooks/use-server-table';
import { useToast } from '../../hooks/use-toast';
import { extractApiErrorMessage } from '../../lib/api-client';
import { PageHeader } from '../../components/common/PageHeader';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

export function EligibilityPanel() {
  const [offeringId, setOfferingId] = useState('');
  // Remount the workflow on offering change: no old preview or decisions survive the change.
  const offerings = useQuery({ queryKey: ['academic-offerings'], queryFn: gradesApi.getAcademicOfferings });
  return <div className="space-y-6">
    <PageHeader title="Điều kiện tham gia học phần" description="Nhập quyết định từ nguồn học vụ chính thức, xét duyệt có lý do rồi mới ghi danh. Không suy điều kiện từ GPA hoặc số tín chỉ." />
    {offerings.isError && <p role="alert">{extractApiErrorMessage(offerings.error)}</p>}
    <FormField label="Đợt học phần" required><Select aria-label="Đợt xét điều kiện" value={offeringId} disabled={offerings.isFetching} onChange={e => setOfferingId(e.target.value)}>
      <option value="">Chọn đợt học phần</option>{offerings.data?.offerings.map(o => <option key={o.id} value={o.id}>{o.name} · {o.status}</option>)}
    </Select></FormField>
    {offeringId && <EligibilityWorkflow key={offeringId} offeringId={offeringId} editable={['OPEN', 'ACTIVE'].includes(offerings.data?.offerings.find(o => o.id === offeringId)?.status ?? '')} />}
  </div>;
}

function EligibilityWorkflow({ offeringId, editable }: { offeringId: string; editable: boolean }) {
  const { toast } = useToast();
  const cache = useQueryClient();
  const table = useServerTable('student_code', 'asc');
  const [status, setStatus] = useState<EligibilityStatus | ''>('');
  const [source, setSource] = useState<string | File>('');
  const [preview, setPreview] = useState<EligibilityPreview | null>(null);
  const [selection, setSelection] = useState<{ row: EligibilityCheck; status: Exclude<EligibilityStatus, 'PENDING'> } | null>(null);
  const checks = useQuery({ queryKey: ['academic-eligibility', offeringId, table.params, status], queryFn: () => academicApi.eligibility(offeringId, { ...table.params, status: status || undefined }) });
  const refresh = () => { void cache.invalidateQueries({ queryKey: ['academic-eligibility', offeringId] }); };
  const fail = (error: unknown) => toast({ title: extractApiErrorMessage(error), variant: 'error' });
  const importing = useMutation({
    mutationFn: (mode: 'PREVIEW' | 'COMMIT') => academicApi.importEligibility({ offeringId, source, mode, previewToken: preview?.preview_token ?? undefined }),
    onSuccess: (result, mode) => {
      if (mode === 'PREVIEW') setPreview(result);
      else { setPreview(null); refresh(); toast({ title: `Đã lưu ${result.imported_count} quyết định điều kiện`, variant: 'success' }); }
    },
    onError: error => { setPreview(null); fail(error); },
  });
  const review = useMutation({
    mutationFn: (reason: string) => {
      if (!selection) throw new Error('Chưa chọn quyết định');
      return academicApi.reviewEligibility(selection.row.id, { expected_status: selection.row.status, status: selection.status, reason });
    },
    onSuccess: () => { setSelection(null); setPreview(null); refresh(); toast({ title: 'Đã lưu quyết định xét duyệt', variant: 'success' }); },
    onError: error => { fail(error); refresh(); },
  });
  const columns: DataColumn<EligibilityCheck>[] = [
    { key: 'student_code', header: 'Mã SV', sortable: true, render: r => r.student_code },
    { key: 'student_name', header: 'Họ tên', sortable: true, render: r => r.student_name },
    { key: 'status', header: 'Trạng thái', sortable: true, render: r => r.status },
    { key: 'reason', header: 'Lý do', render: r => r.reason ?? '—' },
    { key: 'reviewer_name', header: 'Người duyệt', render: r => r.reviewer_name ?? '—' },
    { key: 'actions', header: 'Xét duyệt', render: r => <div className="flex gap-2">{(['APPROVED', 'REJECTED', 'OVERRIDDEN'] as const).map(next => <Button key={next} size="sm" variant="outline" disabled={!editable || checks.isFetching || review.isPending} onClick={() => setSelection({ row: r, status: next })}>{next === 'APPROVED' ? 'Duyệt' : next === 'REJECTED' ? 'Từ chối' : 'Ngoại lệ'}</Button>)}</div> },
  ];
  return <div className="space-y-6">
    {!editable && <p>Đợt chưa mở hoặc đã đóng: chỉ xem quyết định đã lưu.</p>}
    {editable && <Card><CardContent className="space-y-4">
      <p className="text-xs">CSV UTF-8/XLSX có header <code>student_code,status,reason</code>, tối đa 500 dòng. Trạng thái nhập: PENDING, APPROVED, REJECTED. Ngoại lệ chỉ qua xét duyệt có lý do. Nhập điều kiện không tự tạo tài khoản hoặc ghi danh.</p>
      <FormField label="File quyết định điều kiện"><input aria-label="File quyết định điều kiện" type="file" accept=".csv,.xlsx" disabled={importing.isPending} onChange={e => { setSource(e.target.files?.[0] ?? ''); setPreview(null); }} /></FormField>
      {source instanceof File && <p>{source.name}</p>}
      <Textarea aria-label="Nội dung CSV điều kiện" rows={5} value={typeof source === 'string' ? source : ''} disabled={importing.isPending} onChange={e => { setSource(e.target.value); setPreview(null); }} />
      <Button loading={importing.isPending} disabled={!(source instanceof File ? source.size : source.trim())} onClick={() => importing.mutate('PREVIEW')}>Kiểm tra điều kiện từ máy chủ</Button>
      {preview && <div className="space-y-3">
        <p role="status">{preview.error_count} dòng lỗi · chưa ghi dữ liệu</p>
        <table className="w-full text-left text-xs"><thead><tr><th>Dòng</th><th>Mã SV</th><th>Họ tên</th><th>Kiểm tra</th></tr></thead><tbody>{preview.rows?.map(r => <tr key={r.line}><td>{r.line}</td><td>{r.student_code}</td><td>{r.full_name ?? '—'}</td><td>{r.errors.length ? r.errors.join('; ') : 'Hợp lệ'}</td></tr>)}</tbody></table>
        <Button disabled={!preview.preview_token || preview.error_count > 0} loading={importing.isPending} onClick={() => importing.mutate('COMMIT')}>Lưu quyết định điều kiện</Button>
      </div>}
    </CardContent></Card>}
    <DataTable data={checks.data?.data ?? []} columns={columns} rowKey={r => r.id} pageSize={table.pageSize} emptyTitle="Chưa có quyết định điều kiện" searchPlaceholder="Tìm mã SV hoặc họ tên" toolbarRight={<Select aria-label="Lọc trạng thái điều kiện" value={status} onChange={e => { setStatus(e.target.value as EligibilityStatus | ''); table.resetPage(); }}><option value="">Mọi trạng thái</option>{['PENDING', 'APPROVED', 'REJECTED', 'OVERRIDDEN'].map(value => <option key={value}>{value}</option>)}</Select>} server={{ ...table, total: checks.data?.meta?.total ?? 0, isLoading: checks.isFetching, error: checks.isError ? extractApiErrorMessage(checks.error) : null }} />
    <ApprovalModal open={!!selection} onOpenChange={open => { if (!open && !review.isPending) setSelection(null); }} title={`Xét điều kiện: ${selection?.status ?? ''}`} description={selection ? `${selection.row.student_code} · ${selection.row.student_name}. Quyết định được lưu với người duyệt và lý do.` : ''} loading={review.isPending} onSubmit={reason => review.mutate(reason)} />
  </div>;
}
