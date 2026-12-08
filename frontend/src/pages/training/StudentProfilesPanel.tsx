import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { academicApi, type StudentProfile } from '../../features/academic/api';
import type { UserStatus } from '../../types';
import { useServerTable } from '../../hooks/use-server-table';
import { useToast } from '../../hooks/use-toast';
import { extractApiErrorMessage } from '../../lib/api-client';
import { classifyGpaTier, formatGpa } from '../../lib/business-rules';
import { PageHeader } from '../../components/common/PageHeader';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';
import { Button } from '../../components/ui/button';

export function StudentProfilesPanel() {
  const [selected, setSelected] = useState<StudentProfile | null>(null);
  const [name, setName] = useState('');
  const [gpaInput, setGpaInput] = useState('');
  const [approve, setApprove] = useState(false);
  const [status, setStatus] = useState<UserStatus | ''>('');
  const [classId, setClassId] = useState('');
  const table = useServerTable('student_code', 'asc');
  const { toast } = useToast();
  const cache = useQueryClient();
  const catalog = useQuery({ queryKey: ['academic-catalog'], queryFn: academicApi.catalog });
  const profiles = useQuery({ queryKey: ['academic-students', table.params, status, classId], queryFn: () => academicApi.studentProfiles({ ...table.params, account_status: status || undefined, class_id: classId || undefined }) });
  const fail = (error: unknown) => toast({ title: extractApiErrorMessage(error), variant: 'error' });
  const trimmedGpa = gpaInput.trim().replace(',', '.');
  const gpaValid = trimmedGpa === '' || (/^\d+(\.\d{1,2})?$/.test(trimmedGpa) && Number(trimmedGpa) >= 0 && Number(trimmedGpa) <= 4);
  const parsedGpa = trimmedGpa === '' ? null : Math.round(Number(trimmedGpa) * 100) / 100;
  const gpaChanged = Boolean(selected && gpaValid && parsedGpa !== (selected.gpa ?? null));
  const nameChanged = Boolean(selected && name.trim() && name.trim() !== selected.full_name);

  const edit = useMutation({
    mutationFn: (reason: string) => {
      if (!selected) throw new Error('Chưa chọn hồ sơ');
      return academicApi.correctStudentName(selected.user_id, {
        full_name: name.trim(),
        ...(gpaChanged ? { gpa: parsedGpa } : {}),
        expected_revision: selected.revision,
        reason,
      });
    },
    onSuccess: () => {
      setApprove(false); setSelected(null);
      for (const key of ['academic-students', 'academic-enrollments', 'academic-eligibility']) void cache.invalidateQueries({ queryKey: [key] });
      toast({ title: 'Đã lưu đính chính hồ sơ chính thức', variant: 'success' });
    },
    onError: error => { fail(error); setApprove(false); void cache.invalidateQueries({ queryKey: ['academic-students'] }); },
  });
  const invite = useMutation({
    mutationFn: academicApi.sendStudentInvitation,
    onSuccess: result => toast({ title: result.message, variant: 'success' }),
    onError: fail,
  });
  const columns: DataColumn<StudentProfile>[] = [
    { key: 'student_code', header: 'Mã SV', sortable: true, render: r => r.student_code },
    { key: 'full_name', header: 'Họ tên', sortable: true, render: r => r.full_name },
    { key: 'class_code', header: 'Lớp', sortable: true, render: r => `${r.class_code} · ${r.cohort}` },
    { key: 'gpa', header: 'GPA', sortable: true, render: r => r.gpa != null ? `${formatGpa(r.gpa)} · ${classifyGpaTier(r.gpa)}` : '—' },
    { key: 'email', header: 'Email / Tài khoản', render: r => <div>{r.email}<br />{r.username}</div> },
    { key: 'account_status', header: 'Trạng thái tài khoản', sortable: true, render: r => r.account_status },
    { key: 'actions', header: 'Thao tác', render: r => <div className="flex gap-2"><Button variant="outline" size="sm" disabled={profiles.isFetching || edit.isPending} onClick={() => { setSelected(r); setName(r.full_name); setGpaInput(r.gpa != null ? r.gpa.toFixed(2) : ''); }}>Đính chính họ tên</Button><Button variant="outline" size="sm" disabled={r.account_status !== 'INVITED' || profiles.isFetching || invite.isPending} onClick={() => invite.mutate(r.user_id)}>Gửi lại lời mời</Button></div> },
  ];
  return <div className="space-y-6">
    <PageHeader title="Hồ sơ sinh viên chính thức" description="Đào tạo theo khoa/toàn trường quản lý hồ sơ đã nhập. Quyền riêng một đợt không cấp quyền sửa danh tính. Không tự đổi mã SV, email hoặc chuyển lớp tại đây." />
    {catalog.isError && <p role="alert">{extractApiErrorMessage(catalog.error)}</p>}
    <div className="flex gap-3">
      <Select aria-label="Lớp lọc hồ sơ" value={classId} disabled={catalog.isFetching || catalog.isError} onChange={e => { setClassId(e.target.value); table.resetPage(); }}><option value="">Mọi lớp trong phạm vi</option>{catalog.data?.classes.map(c => <option key={c.id} value={c.id}>{c.code} · {c.cohort}</option>)}</Select>
      <Select aria-label="Trạng thái tài khoản sinh viên" value={status} onChange={e => { setStatus(e.target.value as UserStatus | ''); table.resetPage(); }}><option value="">Mọi trạng thái tài khoản</option>{['INVITED', 'ACTIVE', 'LOCKED', 'SUSPENDED', 'DISABLED'].map(value => <option key={value}>{value}</option>)}</Select>
    </div>
    {selected && <Card><CardContent className="space-y-3"><p>{selected.student_code} · {selected.class_code} · {selected.email}</p><div className="grid grid-cols-1 sm:grid-cols-2 gap-3"><FormField label="Họ tên chính thức" required><Input aria-label="Họ tên đính chính" value={name} maxLength={200} disabled={edit.isPending} onChange={e => setName(e.target.value)} /></FormField><FormField label="GPA (thang 4.0 · tùy chọn)" error={!gpaValid ? 'GPA phải từ 0.00 đến 4.00 (tối đa 2 chữ số thập phân)' : undefined}><Input aria-label="GPA đính chính" type="number" min="0" max="4" step="0.01" placeholder="vd: 3.45" value={gpaInput} disabled={edit.isPending} onChange={e => setGpaInput(e.target.value)} /></FormField></div><Button disabled={!name.trim() || !gpaValid || (!nameChanged && !gpaChanged) || edit.isPending} onClick={() => setApprove(true)}>Xác nhận đính chính</Button><Button variant="outline" disabled={edit.isPending} onClick={() => setSelected(null)}>Hủy đính chính</Button></CardContent></Card>}
    <DataTable data={profiles.data?.data ?? []} columns={columns} rowKey={r => r.user_id} pageSize={table.pageSize} emptyTitle="Chưa có hồ sơ sinh viên trong phạm vi" searchPlaceholder="Tìm mã SV, họ tên, email hoặc lớp" server={{ ...table, total: profiles.data?.meta?.total ?? 0, isLoading: profiles.isFetching, error: profiles.isError ? extractApiErrorMessage(profiles.error) : null }} />
    <ApprovalModal open={approve} onOpenChange={open => { if (!edit.isPending) setApprove(open); }} title="Quyết định đính chính hồ sơ" description="Ghi lý do sau khi đối chiếu hồ sơ học vụ chính thức. Quyết định giữ nguyên mã SV, lớp và tài khoản." loading={edit.isPending} onSubmit={reason => edit.mutate(reason)} />
  </div>;
}
