import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminApi, type AdminUserRow } from '../../features/admin/api';
import type { Assignment } from '../../features/admin/access-types';
import { useAuth } from '../../features/auth/auth-context';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Card, CardContent } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { emptyGrant, grantPayload, period, PeriodFields, RoleScopeFields, scopeSummary } from './RoleScopeFields';

function localTime(value: string | null) {
  if (!value) return '';
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
}
export function AdminRolesPanel({ user, onClose }: { user: AdminUserRow; onClose: () => void }) {
  const { me } = useAuth();
  const own = me?.user.id === user.id;
  const [fields, setFields] = useState(emptyGrant);
  const [editing, setEditing] = useState<Assignment | null>(null);
  const [editingRevision, setEditingRevision] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [decision, setDecision] = useState<{ type: 'GRANT' | 'PERIOD' | 'REVOKE'; row?: Assignment; revision: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const roles = useQuery({ queryKey: ['admin-role-assignments', user.id], queryFn: () => adminApi.userRoles(user.id), refetchInterval: 15000 });
  const catalog = useQuery({ queryKey: ['admin-role-catalog'], queryFn: adminApi.roleCatalog });
  const cache = useQueryClient();
  const { toast } = useToast();
  const canGrant = !own && ['INVITED', 'ACTIVE'].includes(roles.data?.account_status ?? '');
  const changing = useMutation({
    mutationFn: (reason: string) => {
      if (!roles.data || !decision) throw new Error('Cần tải lại danh sách quyền');
      const common = { expected_revision: decision.revision, reason };
      if (decision.type === 'GRANT') return adminApi.assignRole(user.id, { ...grantPayload(fields), ...common });
      if (!decision.row) throw new Error('Chưa chọn quyền');
      if (decision.type === 'REVOKE') return adminApi.revokeRole(user.id, decision.row.id, common);
      const dates = period(start, end);
      if (start === localTime(decision.row.valid_from)) dates.valid_from = decision.row.valid_from;
      if (end === localTime(decision.row.valid_to)) dates.valid_to = decision.row.valid_to;
      return adminApi.changeRolePeriod(user.id, decision.row.id, { ...common, ...dates });
    },
    onSuccess: result => {
      cache.setQueryData(['admin-role-assignments', user.id], result);
      setDecision(null); setEditing(null); setFields(emptyGrant); setError(null);
      for (const key of ['admin-users', 'admin-audit-logs', 'academic-staff-candidates']) void cache.invalidateQueries({ queryKey: [key] });
      toast({ title: 'Đã lưu quyết định phân quyền và thu hồi phiên cũ', variant: 'success' });
    },
    onError: err => { setDecision(null); setEditing(null); setError(extractApiErrorMessage(err)); void roles.refetch(); },
  });
  const busy = changing.isPending || roles.isFetching;
  const columns: DataColumn<Assignment>[] = [
    { key: 'role_code', header: 'Vai trò', render: r => r.role_code },
    { key: 'scope', header: 'Phạm vi', render: r => <div>{r.faculty_name ?? 'Toàn trường'}{r.offering_name && <><br />{r.offering_name}</>}</div> },
    { key: 'period', header: 'Thời hạn', render: r => <div>{r.valid_from ? formatDateTimeVN(r.valid_from) : 'Không giới hạn bắt đầu'}<br />{r.valid_to ? formatDateTimeVN(r.valid_to) : 'Không giới hạn kết thúc'}</div> },
    { key: 'state', header: 'Hiệu lực lần tải gần nhất', render: r => r.state },
    { key: 'actions', header: 'Thao tác', render: r => <div className="flex gap-2"><Button variant="outline" size="sm" disabled={!canGrant || r.role_code === 'ENTERPRISE' || busy} onClick={() => { setEditing(r); setEditingRevision(roles.data?.revision ?? ''); setStart(localTime(r.valid_from)); setEnd(localTime(r.valid_to)); setError(null); }}>Đổi thời hạn</Button><Button variant="outline" size="sm" disabled={own || r.role_code === 'ENTERPRISE' || busy} onClick={() => { setError(null); setDecision({ type: 'REVOKE', row: r, revision: roles.data?.revision ?? '' }); }}>Thu hồi quyền</Button></div> },
  ];
  return <Card><CardContent className="space-y-4">
    <p className="font-semibold">Phân quyền: {user.username} · {user.email}</p>
    <p className="text-xs">Thay đổi được lưu với lý do và thu hồi tất cả phiên cũ. Quyền doanh nghiệp quản lý qua liên kết DN. Không tự sửa quyền tài khoản đang thao tác.</p>
    {error && <p role="alert">{error}</p>}
    {roles.isPending && <p role="status">Đang tải quyền…</p>}
    {roles.isError && <p role="alert">{extractApiErrorMessage(roles.error)}</p>}
    {catalog.isError && <p role="alert">{extractApiErrorMessage(catalog.error)}</p>}
    {roles.data && !roles.isError && <DataTable data={roles.data.assignments} columns={columns} rowKey={r => r.id} emptyTitle="Tài khoản chưa có vai trò" />}
    {canGrant && roles.data && !roles.isError && catalog.data && <form className="space-y-3" onSubmit={e => { e.preventDefault(); try { if (editing) period(start, end); else grantPayload(fields); setError(null); setDecision({ type: editing ? 'PERIOD' : 'GRANT', row: editing ?? undefined, revision: editing ? editingRevision : roles.data.revision }); } catch (err) { setError(extractApiErrorMessage(err)); } }}>
      {editing ? <><p>Đổi thời hạn: {editing.role_code} · {editing.faculty_name ?? 'Toàn trường'}</p><PeriodFields start={start} end={end} onChange={(a, b) => { setStart(a); setEnd(b); }} disabled={busy} /></> : <RoleScopeFields catalog={catalog.data} fields={fields} onChange={setFields} disabled={busy} />}
      <Button type="submit" disabled={busy || (!editing && !fields.role)}>{editing ? 'Lưu thời hạn quyền' : 'Cấp thêm vai trò'}</Button>
      {editing && <Button type="button" variant="outline" disabled={busy} onClick={() => setEditing(null)}>Hủy đổi thời hạn</Button>}
    </form>}
    <Button variant="outline" disabled={changing.isPending} onClick={onClose}>Đóng quản lý quyền</Button>
    <ApprovalModal open={!!decision} onOpenChange={open => { if (!open && !changing.isPending) setDecision(null); }} title={decision?.type === 'REVOKE' ? 'Quyết định thu hồi quyền' : decision?.type === 'PERIOD' ? 'Quyết định đổi thời hạn' : 'Quyết định cấp quyền'} description={`${user.username} · ${decision?.row?.role_code ?? fields.role} · ${decision?.row ? `${decision.row.faculty_name ?? 'Toàn trường'} · ${decision.row.offering_name ?? ''}` : scopeSummary(catalog.data, fields)} · ${decision?.type === 'PERIOD' ? `${start || 'Hiệu lực ngay'} → ${end || 'Không hạn kết thúc'}` : decision?.type === 'GRANT' ? `${fields.start || 'Hiệu lực ngay'} → ${fields.end || 'Không hạn kết thúc'}` : 'Thu hồi gán quyền này'}. Người dùng phải đăng nhập lại sau thay đổi.`} loading={changing.isPending} onSubmit={reason => changing.mutate(reason)} />
  </CardContent></Card>;
}
