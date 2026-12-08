import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { academicApi, type StaffProfile, type StaffFields } from '../../features/academic/api';
import { useAuth } from '../../features/auth/auth-context';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useServerTable } from '../../hooks/use-server-table';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Card, CardContent } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { FormField, Input, Select, Textarea } from '../../components/ui/input';

export function StaffProfilesPanel() {
  const [faculty, setFaculty] = useState('');
  const { me } = useAuth();
  const catalog = useQuery({ queryKey: ['academic-catalog'], queryFn: academicApi.catalog });
  const grants = me?.roles.filter(r => r.role_code === 'TRAINING' && !r.offering_id) ?? [];
  const faculties = catalog.data?.faculties.filter(f => grants.some(r => !r.faculty_id || r.faculty_id === f.id)) ?? [];
  return <div className="space-y-6">
    <PageHeader title="Hồ sơ cán bộ chính thức" description="Tạo hồ sơ từ tài khoản đã được mời/cấp vai trò cán bộ còn hiệu lực đúng khoa. Hồ sơ không tự cấp quyền, kích hoạt tài khoản hoặc tạo dữ liệu mẫu." />
    {catalog.isError && <p role="alert">{extractApiErrorMessage(catalog.error)}</p>}
    <FormField label="Khoa quản lý hồ sơ" required><Select aria-label="Khoa hồ sơ cán bộ" value={faculty} disabled={catalog.isFetching} onChange={e => setFaculty(e.target.value)}><option value="">Chọn khoa trong phạm vi quản lý</option>{faculties.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</Select></FormField>
    {faculty && <StaffWorkflow key={faculty} facultyId={faculty} />}
  </div>;
}

function StaffWorkflow({ facultyId }: { facultyId: string }) {
  const table = useServerTable('staff_code', 'asc');
  const [candidatePage, setCandidatePage] = useState(1);
  const [candidateSearch, setCandidateSearch] = useState('');
  const [userId, setUserId] = useState('');
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [title, setTitle] = useState('');
  const [expertise, setExpertise] = useState('');
  const [limit, setLimit] = useState('');
  const [editing, setEditing] = useState<StaffProfile | null>(null);
  const [approval, setApproval] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cache = useQueryClient();
  const { toast } = useToast();
  const candidates = useQuery({ queryKey: ['academic-staff-candidates', facultyId, candidatePage, candidateSearch], queryFn: () => academicApi.staffCandidates({ faculty_id: facultyId, page: candidatePage, page_size: 10, search: candidateSearch || undefined }), enabled: !editing });
  const profiles = useQuery({ queryKey: ['academic-staff', facultyId, table.params], queryFn: () => academicApi.staffProfiles({ faculty_id: facultyId, ...table.params }) });
  const reset = () => { setEditing(null); setUserId(''); setCode(''); setName(''); setTitle(''); setExpertise(''); setLimit(''); setError(null); };
  const saving = useMutation({
    mutationFn: (reason: string) => {
      const fields: StaffFields = { full_name: name.trim(), title: title.trim() || null, expertise: expertise.trim() || null, max_supervisions: limit === '' ? null : Number(limit) };
      return editing ? academicApi.editStaff(editing.user_id, { ...fields, expected_revision: editing.revision, reason }) : academicApi.createStaff({ ...fields, user_id: userId, faculty_id: facultyId, staff_code: code.trim(), reason });
    },
    onSuccess: () => { setApproval(false); reset(); setCandidatePage(1); for (const key of ['academic-staff', 'academic-staff-candidates', 'admin-users']) void cache.invalidateQueries({ queryKey: [key] }); toast({ title: 'Đã lưu hồ sơ cán bộ và quyết định học vụ', variant: 'success' }); },
    onError: err => { setApproval(false); setError(extractApiErrorMessage(err)); void cache.invalidateQueries({ queryKey: ['academic-staff'] }); void cache.invalidateQueries({ queryKey: ['academic-staff-candidates'] }); },
  });
  const columns: DataColumn<StaffProfile>[] = [
    { key: 'staff_code', header: 'Mã cán bộ', sortable: true, render: r => r.staff_code },
    { key: 'full_name', header: 'Họ tên', sortable: true, render: r => r.full_name ?? '—' },
    { key: 'email', header: 'Email / Tài khoản', render: r => <div>{r.email}<br />{r.username} · {r.account_status}</div> },
    { key: 'title', header: 'Chức danh', render: r => r.title ?? '—' },
    { key: 'max_supervisions', header: 'Giới hạn hướng dẫn', sortable: true, render: r => r.max_supervisions === null ? '15 (mặc định)' : r.max_supervisions },
    { key: 'actions', header: 'Thao tác', render: r => <Button variant="outline" size="sm" disabled={saving.isPending || profiles.isFetching} onClick={() => { setEditing(r); setUserId(r.user_id); setCode(r.staff_code); setName(r.full_name ?? ''); setTitle(r.title ?? ''); setExpertise(r.expertise ?? ''); setLimit(r.max_supervisions === null ? '' : String(r.max_supervisions)); setError(null); }}>Sửa hồ sơ cán bộ</Button> },
  ];
  return <div className="space-y-6">
    <Card><CardContent className="space-y-3">
      <form className="space-y-3" onSubmit={e => { e.preventDefault(); setError(null); setApproval(true); }}>
        {editing ? <p>{editing.email} · {editing.username}. Khoa và mã cán bộ chỉ đọc.</p> : <>
          <FormField label="Tìm tài khoản cán bộ"><Input aria-label="Tìm tài khoản cán bộ" maxLength={200} value={candidateSearch} onChange={e => { setCandidateSearch(e.target.value); setCandidatePage(1); setUserId(''); }} /></FormField>
          {candidates.isError && <p role="alert">{extractApiErrorMessage(candidates.error)}</p>}
          <FormField label="Tài khoản đủ vai trò" required><Select aria-label="Tài khoản cán bộ đủ quyền" value={userId} required disabled={candidates.isFetching || candidates.isError} onChange={e => setUserId(e.target.value)}><option value="">Chọn tài khoản thực đã được cấp quyền</option>{candidates.data?.data.map(c => <option key={c.id} value={c.id}>{c.username} · {c.email} · {c.status}</option>)}</Select></FormField>
          {candidates.isFetching ? <p role="status">Đang tải tài khoản đủ quyền…</p> : candidates.data && !candidates.isError && <p className="text-xs">{candidates.data.meta?.total} tài khoản phù hợp · trang {candidatePage}. Nếu chưa có, quản trị cần mời/cấp vai trò đúng khoa trước.</p>}
          <div className="flex gap-2"><Button type="button" variant="outline" disabled={candidatePage === 1 || candidates.isFetching} onClick={() => { setCandidatePage(p => p - 1); setUserId(''); }}>Trang tài khoản trước</Button><Button type="button" variant="outline" disabled={candidates.isFetching || candidatePage * 10 >= (candidates.data?.meta?.total ?? 0)} onClick={() => { setCandidatePage(p => p + 1); setUserId(''); }}>Trang tài khoản tiếp</Button></div>
        </>}
        <FormField label="Mã cán bộ" required><Input aria-label="Mã cán bộ chính thức" required maxLength={30} value={code} readOnly={!!editing} onChange={e => setCode(e.target.value)} /></FormField>
        <FormField label="Họ tên" required><Input aria-label="Họ tên cán bộ" required maxLength={200} value={name} onChange={e => setName(e.target.value)} /></FormField>
        <FormField label="Chức danh"><Input aria-label="Chức danh cán bộ" maxLength={100} value={title} onChange={e => setTitle(e.target.value)} /></FormField>
        <FormField label="Chuyên môn"><Textarea aria-label="Chuyên môn cán bộ" maxLength={5000} value={expertise} onChange={e => setExpertise(e.target.value)} /></FormField>
        <FormField label="Giới hạn hướng dẫn" hint="Để trống khi chưa xác định; 0 là không nhận hướng dẫn."><Input aria-label="Giới hạn hướng dẫn cán bộ" type="number" min={0} max={2147483647} step={1} value={limit} onChange={e => setLimit(e.target.value)} /></FormField>
        {error && <p role="alert">{error}</p>}
        <Button type="submit" loading={saving.isPending} disabled={!name.trim() || !code.trim() || (!editing && (!userId || candidates.isFetching))}>{editing ? 'Lưu sửa hồ sơ cán bộ' : 'Tạo hồ sơ cán bộ'}</Button>
        {editing && <Button type="button" variant="outline" disabled={saving.isPending} onClick={reset}>Hủy sửa hồ sơ</Button>}
      </form>
    </CardContent></Card>
    <DataTable data={profiles.data?.data ?? []} columns={columns} rowKey={r => r.user_id} pageSize={table.pageSize} emptyTitle="Chưa có hồ sơ cán bộ trong khoa" searchPlaceholder="Tìm mã cán bộ, họ tên hoặc email" server={{ ...table, total: profiles.data?.meta?.total ?? 0, isLoading: profiles.isFetching, error: profiles.isError ? extractApiErrorMessage(profiles.error) : null }} />
    <ApprovalModal open={approval} onOpenChange={open => { if (!saving.isPending) setApproval(open); }} title={editing ? 'Quyết định sửa hồ sơ cán bộ' : 'Quyết định tạo hồ sơ cán bộ'} description="Ghi lý do sau khi đối chiếu nguồn cán bộ chính thức. Thao tác này không cấp thêm vai trò hoặc kích hoạt tài khoản." loading={saving.isPending} onSubmit={reason => saving.mutate(reason)} />
  </div>;
}
