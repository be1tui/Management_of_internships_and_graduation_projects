import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import { Building2, Eye, MailPlus, Plus, ShieldCheck, X } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { internshipsApi } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { EnterprisePartnership } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { FormField, Input, Select } from '../../components/ui/input';

export function FacultyPartnershipsPage() {
  const { activeRole } = useAuth();
  const isTraining = activeRole === 'TRAINING';
  const isFaculty = activeRole === 'FACULTY';
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [detailTarget, setDetailTarget] = useState<EnterprisePartnership | null>(null);
  const [approveTarget, setApproveTarget] = useState<EnterprisePartnership | null>(null);
  const [inviteTarget, setInviteTarget] = useState<EnterprisePartnership | null>(null);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteUsername, setInviteUsername] = useState('');
  const [inviteName, setInviteName] = useState('');
  const [inviteRole, setInviteRole] = useState<'ADMIN' | 'RECRUITER' | 'SUPERVISOR' | 'VIEWER'>('RECRUITER');
  const [enterpriseName, setEnterpriseName] = useState('');
  const [taxCode, setTaxCode] = useState('');
  const [address, setAddress] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [contactName, setContactName] = useState('');
  const [contactPhone, setContactPhone] = useState('');
  const [website, setWebsite] = useState('');
  const [refNo, setRefNo] = useState('MOU-2026-CNTT-NEW');
  const [validFrom, setValidFrom] = useState(() => new Date().toISOString().slice(0, 10));
  const [validTo, setValidTo] = useState(() => {
    const d = new Date();
    d.setFullYear(d.getFullYear() + 1);
    return d.toISOString().slice(0, 10);
  });
  const [reason, setReason] = useState('Ký kết thỏa thuận hợp tác thực tập');

  const { data: partnerships = [] } = useQuery({
    queryKey: ['partnerships'],
    queryFn: () => internshipsApi.listPartnerships(),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      internshipsApi.createPartnership({
        enterprise_name: enterpriseName.trim(),
        tax_code: taxCode.trim() || undefined,
        address: address.trim() || undefined,
        contact_email: contactEmail.trim() || undefined,
        contact_name: contactName.trim() || undefined,
        contact_phone: contactPhone.trim() || undefined,
        website: website.trim() || undefined,
        reference_no: refNo.trim(),
        valid_from: validFrom,
        valid_to: validTo,
        reason: reason.trim(),
      }),
    onSuccess: () => {
      toast({ title: 'Đã tạo hồ sơ đối tác liên kết', variant: 'success' });
      setCreateOpen(false);
      setEnterpriseName('');
      setTaxCode('');
      setAddress('');
      setContactEmail('');
      setContactName('');
      setContactPhone('');
      setWebsite('');
      void queryClient.invalidateQueries({ queryKey: ['partnerships'] });
    },
    onError: (err) => {
      toast({
        title: 'Không thể lưu đối tác',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const approveMutation = useMutation({
    mutationFn: (target: EnterprisePartnership) =>
      internshipsApi.approvePartnership(target.id, {
        expected_revision: target.revision ?? '',
        reason: 'Khoa xác minh và kích hoạt đối tác liên kết',
      }),
    onSuccess: () => {
      toast({ title: 'Đã kích hoạt đối tác liên kết (ACTIVE)', variant: 'success' });
      setApproveTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['partnerships'] });
    },
    onError: (err) => {
      toast({
        title: 'Không thể kích hoạt đối tác',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      internshipsApi.inviteEnterpriseMember(inviteTarget!.id, {
        email: inviteEmail.trim(),
        username: inviteUsername.trim() || undefined,
        full_name: inviteName.trim() || undefined,
        member_role: inviteRole,
      }),
    onSuccess: (res) => {
      toast({ title: 'Đã gửi lời mời kích hoạt tài khoản DN', description: res.message, variant: 'success' });
      setInviteTarget(null);
      setInviteEmail('');
      setInviteUsername('');
      setInviteName('');
    },
    onError: (err) => {
      toast({
        title: 'Không thể gửi lời mời',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const columns: DataColumn<EnterprisePartnership>[] = [
    {
      key: 'enterprise_name',
      header: 'Doanh nghiệp đối tác',
      sortable: true,
      render: (r) => (
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.enterprise_name}</p>
          <p className="text-xs text-slate-500">
            MST: {r.tax_code ?? '—'} · {r.contact_email ?? '—'}
          </p>
        </div>
      ),
    },
    {
      key: 'reference_no',
      header: 'Số MOU & Hiệu lực',
      render: (r) => (
        <div className="text-xs">
          <p className="font-medium">{r.reference_no}</p>
          <p className="text-slate-500 tabular-nums">
            {formatDateVN(r.valid_from)} – {formatDateVN(r.valid_to)}
          </p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Trạng thái',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: 'Thao tác',
      align: 'right',
      render: (r) => (
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="ghost" onClick={() => setDetailTarget(r)}>
            <Eye className="h-3.5 w-3.5" />
            Chi tiết
          </Button>
          {isFaculty && r.status === 'PENDING' && (
            <Button size="sm" onClick={() => setApproveTarget(r)}>
              <ShieldCheck className="h-3.5 w-3.5" />
              Duyệt & Kích hoạt ACTIVE
            </Button>
          )}
          {isTraining && (
            <Button
              size="sm"
              variant="outline"
              disabled={r.status !== 'ACTIVE'}
              title={
                r.status !== 'ACTIVE'
                  ? 'Chờ Quản lý Khoa duyệt ACTIVE trước khi gửi tài khoản'
                  : 'Gửi email cấp tài khoản cho doanh nghiệp'
              }
              onClick={() => {
                setInviteTarget(r);
                const emailVal = r.contact_email ?? '';
                setInviteEmail(emailVal);
                setInviteUsername(emailVal ? emailVal.split('@')[0].replace(/[^A-Za-z0-9_.-]/g, '_') : '');
                setInviteName('');
                setInviteRole('ADMIN');
              }}
            >
              <MailPlus className="h-3.5 w-3.5" />
              Gửi Email tài khoản DN
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={isFaculty ? 'Duyệt Đối tác Doanh nghiệp' : 'Đối tác Doanh nghiệp liên kết'}
        description={
          isFaculty
            ? 'Quản lý Khoa kiểm tra hồ sơ do Phòng Đào tạo gửi lên và bấm Kích hoạt ACTIVE.'
            : 'Phòng Đào tạo lập hồ sơ đối tác gửi Khoa duyệt, theo dõi thông báo và gửi Email tài khoản cho doanh nghiệp đã được duyệt ACTIVE.'
        }
        actions={
          isTraining ? (
            <Button onClick={() => setCreateOpen(true)}>
              <Plus className="h-4 w-4" />
              Thêm đối tác liên kết
            </Button>
          ) : undefined
        }
      />

      <DataTable
        data={partnerships}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm tên doanh nghiệp, mã số thuế, số MOU..."
      />

      <Dialog.Root open={createOpen} onOpenChange={setCreateOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-lg max-h-[90vh] overflow-y-auto -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <Dialog.Title className="text-base font-semibold">Thêm đối tác liên kết</Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <div className="mt-4 space-y-3">
              <FormField label="Tên pháp lý doanh nghiệp" required>
                <Input value={enterpriseName} onChange={(e) => setEnterpriseName(e.target.value)} />
              </FormField>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Mã số thuế">
                  <Input value={taxCode} onChange={(e) => setTaxCode(e.target.value)} />
                </FormField>
                <FormField label="Số văn bản MOU" required>
                  <Input value={refNo} onChange={(e) => setRefNo(e.target.value)} />
                </FormField>
              </div>
              <FormField label="Địa chỉ">
                <Input value={address} onChange={(e) => setAddress(e.target.value)} />
              </FormField>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Người đại diện liên hệ">
                  <Input
                    value={contactName}
                    onChange={(e) => setContactName(e.target.value)}
                    placeholder="Nguyễn Văn A"
                  />
                </FormField>
                <FormField label="Số điện thoại">
                  <Input
                    value={contactPhone}
                    onChange={(e) => setContactPhone(e.target.value)}
                    placeholder="0901234567"
                  />
                </FormField>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Email nhân sự HR">
                  <Input type="email" value={contactEmail} onChange={(e) => setContactEmail(e.target.value)} />
                </FormField>
                <FormField label="Website doanh nghiệp">
                  <Input
                    type="url"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                    placeholder="https://company.vn"
                  />
                </FormField>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Hiệu lực từ" required>
                  <Input type="date" value={validFrom} onChange={(e) => setValidFrom(e.target.value)} />
                </FormField>
                <FormField label="Hiệu lực đến" required>
                  <Input type="date" value={validTo} onChange={(e) => setValidTo(e.target.value)} />
                </FormField>
              </div>
              <FormField label="Lý do / Ghi chú tạo liên kết" required>
                <Input value={reason} onChange={(e) => setReason(e.target.value)} />
              </FormField>
              <div className="flex justify-end gap-2 pt-2">
                <Dialog.Close asChild>
                  <Button variant="outline">Hủy</Button>
                </Dialog.Close>
                <Button
                  disabled={!enterpriseName.trim() || !refNo.trim() || reason.trim().length < 5}
                  loading={createMutation.isPending}
                  onClick={() => createMutation.mutate()}
                >
                  Lưu đối tác
                </Button>
              </div>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <ConfirmDialog
        open={Boolean(approveTarget)}
        onOpenChange={(o) => !o && setApproveTarget(null)}
        title="Kích hoạt thỏa thuận hợp tác (ACTIVE)?"
        description={`Sau khi kích hoạt, ${approveTarget?.enterprise_name} được phép đăng tin tuyển dụng thực tập trên hệ thống.`}
        confirmLabel="Kích hoạt ACTIVE"
        loading={approveMutation.isPending}
        onConfirm={() => {
          if (approveTarget) approveMutation.mutate(approveTarget);
        }}
      />

      <Dialog.Root open={Boolean(inviteTarget)} onOpenChange={(o) => !o && setInviteTarget(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50 backdrop-blur-xs" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-full max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <Dialog.Title className="text-base font-semibold">
                Cấp &amp; Gửi Email tài khoản: {inviteTarget?.enterprise_name}
              </Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" className="text-slate-400 hover:text-slate-700">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <div className="space-y-3">
              <FormField label="Tên tài khoản đăng nhập" hint="Để trống sẽ tự tạo từ phần trước @ của email">
                <Input
                  value={inviteUsername}
                  onChange={(e) => setInviteUsername(e.target.value)}
                  placeholder="vd: fpt_software"
                />
              </FormField>
              <FormField label="Email nhận tài khoản & kích hoạt" required>
                <Input
                  type="email"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="hr@doanhnghiep.vn"
                />
              </FormField>
              <FormField label="Họ và tên (nếu tạo tài khoản mới)">
                <Input
                  value={inviteName}
                  onChange={(e) => setInviteName(e.target.value)}
                  placeholder="Nguyễn Văn A"
                />
              </FormField>
              <p className="rounded-lg bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs text-slate-600 dark:text-slate-300">
                Email gửi đi sẽ bao gồm <strong>Tên tài khoản</strong>, <strong>Email đăng nhập</strong> và <strong>liên kết kích hoạt</strong> để doanh nghiệp đặt mật khẩu lần đầu.
              </p>
              <FormField label="Vai trò tại doanh nghiệp">
                <Select
                  value={inviteRole}
                  onChange={(e) =>
                    setInviteRole(e.target.value as 'ADMIN' | 'RECRUITER' | 'SUPERVISOR' | 'VIEWER')
                  }
                >
                  <option value="RECRUITER">RECRUITER (Tuyển dụng & lọc CV)</option>
                  <option value="SUPERVISOR">SUPERVISOR (Hướng dẫn & chấm thực tập)</option>
                  <option value="ADMIN">ADMIN (Quản trị viên doanh nghiệp)</option>
                  <option value="VIEWER">VIEWER (Chỉ xem)</option>
                </Select>
              </FormField>
              <div className="flex justify-end gap-2 pt-2">
                <Dialog.Close asChild>
                  <Button variant="outline">Hủy</Button>
                </Dialog.Close>
                <Button
                  disabled={!inviteEmail.trim()}
                  loading={inviteMutation.isPending}
                  onClick={() => inviteMutation.mutate()}
                >
                  Gửi lời mời kích hoạt
                </Button>
              </div>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <Dialog.Root open={Boolean(detailTarget)} onOpenChange={(o) => !o && setDetailTarget(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50 backdrop-blur-xs" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-full max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Building2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <Dialog.Title className="text-base font-semibold">
                  Chi tiết Doanh nghiệp &amp; Liên kết MOU
                </Dialog.Title>
              </div>
              <Dialog.Close asChild>
                <button type="button" className="text-slate-400 hover:text-slate-700">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            {detailTarget && (
              <div className="space-y-4 text-sm">
                <div className="flex items-start justify-between gap-3 rounded-lg bg-slate-50 dark:bg-slate-950/60 p-3 border border-slate-200 dark:border-slate-800">
                  <div>
                    <p className="text-xs text-slate-500">Tên pháp lý doanh nghiệp</p>
                    <p className="font-semibold text-slate-900 dark:text-slate-100 mt-0.5">
                      {detailTarget.enterprise_name}
                    </p>
                  </div>
                  <StatusBadge status={detailTarget.status} />
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <p className="text-slate-500">Mã số thuế</p>
                    <p className="font-mono font-medium mt-0.5">{detailTarget.tax_code ?? '—'}</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Số văn bản MOU</p>
                    <p className="font-medium mt-0.5">{detailTarget.reference_no}</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Email liên hệ / HR</p>
                    <p className="font-medium mt-0.5 break-all">{detailTarget.contact_email ?? '—'}</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Số điện thoại</p>
                    <p className="font-medium mt-0.5">{detailTarget.contact_phone ?? '—'}</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Người đại diện liên hệ</p>
                    <p className="font-medium mt-0.5">{detailTarget.contact_person ?? '—'}</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Website</p>
                    <p className="font-medium mt-0.5 break-all">{detailTarget.website ?? '—'}</p>
                  </div>
                  <div className="col-span-2">
                    <p className="text-slate-500">Địa chỉ</p>
                    <p className="font-medium mt-0.5">{detailTarget.address || '—'}</p>
                  </div>
                  <div>
                    <p className="text-slate-500">Thời hạn hiệu lực MOU</p>
                    <p className="font-medium mt-0.5 tabular-nums">
                      {formatDateVN(detailTarget.valid_from)} – {formatDateVN(detailTarget.valid_to)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-500">Trạng thái duyệt</p>
                    <p className="font-medium mt-0.5">
                      {detailTarget.verified_by_username
                        ? `Đã duyệt bởi ${detailTarget.verified_by_username}`
                        : 'Chưa duyệt'}
                    </p>
                  </div>
                </div>

                <div className="flex justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
                  <Dialog.Close asChild>
                    <Button variant="outline">Đóng</Button>
                  </Dialog.Close>
                  {isFaculty && detailTarget.status === 'PENDING' && (
                    <Button
                      onClick={() => {
                        const target = detailTarget;
                        setDetailTarget(null);
                        setApproveTarget(target);
                      }}
                    >
                      <ShieldCheck className="h-4 w-4" />
                      Duyệt &amp; Kích hoạt ACTIVE
                    </Button>
                  )}
                </div>
              </div>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
