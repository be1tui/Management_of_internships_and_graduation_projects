import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminApi } from '../../features/admin/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useToast } from '../../hooks/use-toast';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';
import { Button } from '../../components/ui/button';
import { emptyGrant, grantPayload, RoleScopeFields, scopeSummary } from './RoleScopeFields';

export function AdminInvitePanel({ onClose }: { onClose: () => void }) {
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [verified, setVerified] = useState(false);
  const [fields, setFields] = useState(emptyGrant);
  const [approve, setApprove] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const catalog = useQuery({ queryKey: ['admin-role-catalog'], queryFn: adminApi.roleCatalog });
  const cache = useQueryClient();
  const { toast } = useToast();
  const invite = useMutation({
    mutationFn: (reason: string) => adminApi.inviteUser({ username: username.trim(), email: email.trim(), roles: [grantPayload(fields)], reason }),
    onSuccess: () => { void cache.invalidateQueries({ queryKey: ['admin-users'] }); toast({ title: 'Đã tạo tài khoản INVITED và SMTP đã nhận thư kích hoạt', variant: 'success' }); onClose(); },
    onError: err => { setApprove(false); setError(extractApiErrorMessage(err)); },
  });
  return <Card><CardContent className="space-y-4">
    <p className="font-semibold">Mời tài khoản từ nguồn chính thức</p><p className="text-xs">Sinh viên dùng import học vụ có hồ sơ chính thức. Doanh nghiệp phải qua liên kết đã xác minh. Form này không tạo mật khẩu hoặc tự kích hoạt tài khoản.</p>
    {catalog.isPending && <p role="status">Đang tải phạm vi cấp quyền…</p>}
    {catalog.isError && <p role="alert">{extractApiErrorMessage(catalog.error)}</p>}
    {catalog.data && <form className="space-y-3" onSubmit={e => { e.preventDefault(); try { grantPayload(fields); setError(null); setApprove(true); } catch (err) { setError(extractApiErrorMessage(err)); } }}>
      <FormField label="Tên đăng nhập chính thức" required><Input aria-label="Tên đăng nhập được mời" minLength={3} maxLength={100} pattern="[A-Za-z0-9_.-]+" required value={username} disabled={invite.isPending} onChange={e => setUsername(e.target.value)} /></FormField>
      <FormField label="Email đã đối chiếu" required><Input aria-label="Email được mời" type="email" maxLength={250} required value={email} disabled={invite.isPending} onChange={e => setEmail(e.target.value)} /></FormField>
      <RoleScopeFields catalog={catalog.data} fields={fields} onChange={setFields} invite disabled={invite.isPending} />
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={verified} disabled={invite.isPending} onChange={e => setVerified(e.target.checked)} />Đã đối chiếu danh sách nhân sự và phạm vi được phê duyệt</label>
      {error && <p role="alert">{error}</p>}
      <Button type="submit" disabled={!verified || !fields.role || invite.isPending}>Xác nhận mời tài khoản</Button>
    </form>}
    <Button variant="outline" disabled={invite.isPending} onClick={onClose}>Đóng form lời mời</Button>
    <ApprovalModal open={approve} onOpenChange={open => { if (!invite.isPending) setApprove(open); }} title="Quyết định mời tài khoản" description={`${username} · ${email} · ${fields.role} · ${scopeSummary(catalog.data, fields)} · ${fields.start || 'Hiệu lực ngay'} → ${fields.end || 'Không hạn kết thúc'}. Tài khoản cần xác minh qua email.`} loading={invite.isPending} onSubmit={reason => invite.mutate(reason)} />
  </CardContent></Card>;
}
