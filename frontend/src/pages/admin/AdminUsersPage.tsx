import React, { useState } from 'react';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Mail, ShieldAlert, Unlock } from 'lucide-react';
import { adminApi, type AdminUserRow } from '../../features/admin/api';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { UserStatus } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { Select } from '../../components/ui/input';
import { useServerTable } from '../../hooks/use-server-table';
import { extractApiErrorMessage } from '../../lib/api-client';
import { AdminRolesPanel } from './AdminRolesPanel';
import { AdminInvitePanel } from './AdminInvitePanel';
import { AdminBulkImportPanel } from './AdminBulkImportPanel';

export function AdminUsersPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const table = useServerTable();
  const [status, setStatus] = useState<UserStatus | ''>('');
  const [rolesTarget, setRolesTarget] = useState<AdminUserRow | null>(null);
  const [showInvite, setShowInvite] = useState(false);
  const [showBulkImport, setShowBulkImport] = useState(false);
  const [statusTarget, setStatusTarget] = useState<{
    user: AdminUserRow;
    nextStatus: UserStatus;
  } | null>(null);

  const usersQuery = useQuery({
    queryKey: ['admin-users', table.params, status],
    queryFn: () => adminApi.listUsers({ ...table.params, status: status || undefined }),
    placeholderData: keepPreviousData,
  });
  const users = usersQuery.data?.data ?? [];

  const statusMutation = useMutation({
    mutationFn: ({ userId, status, reason }: { userId: string; status: UserStatus; reason: string }) =>
      adminApi.changeUserStatus(userId, { status, reason }),
    onSuccess: () => {
      toast({
        title: 'Đã cập nhật trạng thái tài khoản & thu hồi phiên cũ',
        variant: 'success',
      });
      setStatusTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['admin-users'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const inviteMutation = useMutation({
    mutationFn: (userId: string) => adminApi.resendInvite(userId),
    onSuccess: (res) => {
      toast({ title: 'Đã gửi lại lời mời kích hoạt', description: res.message, variant: 'success' });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const columns: DataColumn<AdminUserRow>[] = [
    {
      key: 'full_name',
      header: 'Người dùng',
      sortable: true,
      render: (r) => (
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.full_name}</p>
          <p className="text-xs text-slate-500">
            {r.email} · @{r.username}
          </p>
        </div>
      ),
    },
    {
      key: 'roles',
      header: 'Vai trò gán phạm vi',
      render: (r) => (
        <span className="text-xs text-slate-700 dark:text-slate-300">
          {r.roles.map((role) => role.role_code).join(' · ')}
        </span>
      ),
    },
    {
      key: 'last_login_at',
      header: 'Đăng nhập cuối',
      render: (r) => <span className="text-xs tabular-nums">{formatDateTimeVN(r.last_login_at)}</span>,
    },
    {
      key: 'status',
      header: 'Trạng thái',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: 'Quản trị tài khoản',
      align: 'right',
      render: (r) => (
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="outline" disabled={usersQuery.isFetching} onClick={() => { setRolesTarget(r); setShowInvite(false); }}>Quản lý quyền</Button>
          <Button
            size="sm"
            variant="outline"
            loading={inviteMutation.isPending}
            disabled={r.status !== 'INVITED'}
            title={r.status === 'INVITED' ? 'Gửi lời mời qua email đã được cấp' : 'Tài khoản không ở trạng thái chờ kích hoạt'}
            onClick={() => inviteMutation.mutate(r.id)}
          >
            <Mail className="h-3.5 w-3.5" />
            Gửi lời mời
          </Button>
          {r.status === 'ACTIVE' ? (
            <Button
              size="sm"
              variant="danger"
              onClick={() => setStatusTarget({ user: r, nextStatus: 'LOCKED' })}
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              Khóa
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              disabled={r.status === 'INVITED'}
              title={r.status === 'INVITED' ? 'Cần kích hoạt qua lời mời đã xác minh' : undefined}
              onClick={() => setStatusTarget({ user: r, nextStatus: 'ACTIVE' })}
            >
              <Unlock className="h-3.5 w-3.5" />
              Mở khóa
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Quản lý người dùng & Phân quyền RBAC"
        description="Hệ thống không có đăng ký tự do. Quản trị viên quản lý trạng thái, gửi lời mời kích hoạt và thu hồi phiên khi thay đổi quyền."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => { setShowBulkImport(v => !v); setShowInvite(false); setRolesTarget(null); }}>
              Import Excel (nhiều vai trò)
            </Button>
            <Button onClick={() => { setShowInvite(value => !value); setShowBulkImport(false); setRolesTarget(null); }}>
              Mời tài khoản mới
            </Button>
          </div>
        }
      />

      {showBulkImport && <AdminBulkImportPanel onClose={() => setShowBulkImport(false)} />}
      {showInvite && <AdminInvitePanel onClose={() => setShowInvite(false)} />}
      {rolesTarget && <AdminRolesPanel key={rolesTarget.id} user={rolesTarget} onClose={() => setRolesTarget(null)} />}

      <DataTable
        data={users}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm họ tên, email, username, vai trò..."
        pageSize={table.pageSize}
        server={{ ...table, total: usersQuery.data?.meta?.total ?? 0, isLoading: usersQuery.isPending || usersQuery.isPlaceholderData, error: usersQuery.isError ? extractApiErrorMessage(usersQuery.error) : null }}
        toolbarRight={<Select aria-label="Trạng thái tài khoản" value={status} onChange={(event) => { setStatus(event.target.value as UserStatus | ''); table.resetPage(); }}><option value="">Mọi trạng thái</option>{['INVITED', 'ACTIVE', 'LOCKED', 'SUSPENDED', 'DISABLED'].map(value => <option key={value} value={value}>{value}</option>)}</Select>}
      />

      <ApprovalModal
        open={Boolean(statusTarget)}
        onOpenChange={(o) => !o && setStatusTarget(null)}
        title={
          statusTarget?.nextStatus === 'LOCKED'
            ? 'Khóa tài khoản người dùng?'
            : 'Kích hoạt lại tài khoản?'
        }
        description={`Tài khoản: ${statusTarget?.user.full_name} (${statusTarget?.user.email}). Toàn bộ phiên hiện có sẽ bị thu hồi và authz_version được tăng.`}
        variant={statusTarget?.nextStatus === 'LOCKED' ? 'danger' : 'primary'}
        confirmLabel="Xác nhận"
        loading={statusMutation.isPending}
        onSubmit={(reason) => {
          if (statusTarget) {
            statusMutation.mutate({
              userId: statusTarget.user.id,
              status: statusTarget.nextStatus,
              reason,
            });
          }
        }}
      />
    </div>
  );
}
