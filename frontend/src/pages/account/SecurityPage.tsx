import React, { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, Laptop, LogOut, ShieldAlert } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { authApi } from '../../features/auth/api';
import { useAuth } from '../../features/auth/auth-context';
import { changePasswordSchema, type ChangePasswordValues } from '../../lib/validators';
import { evaluatePasswordStrength } from '../../lib/business-rules';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function SecurityPage() {
  const { logoutAll } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [confirmLogoutAll, setConfirmLogoutAll] = useState(false);

  const { data: sessions = [] } = useQuery({
    queryKey: ['me-sessions'],
    queryFn: () => authApi.getSessions(),
  });

  const revokeMutation = useMutation({
    mutationFn: (id: string) => authApi.revokeSession(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['me-sessions'] });
      toast({ title: 'Đã thu hồi phiên đăng nhập', variant: 'success' });
    },
  });

  const {
    register,
    handleSubmit,
    watch,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ChangePasswordValues>({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: { current_password: '', new_password: '', confirm_password: '' },
  });

  const newPwd = watch('new_password') || '';
  const strength = evaluatePasswordStrength(newPwd);

  const onChangePassword = async (values: ChangePasswordValues) => {
    try {
      const res = await authApi.changePassword({
        current_password: values.current_password,
        new_password: values.new_password,
      });
      toast({ title: 'Đổi mật khẩu thành công', description: res.message, variant: 'success' });
      reset();
      await logoutAll().catch(() => undefined);
      navigate('/login', { replace: true });
    } catch {
      toast({ title: 'Mật khẩu hiện tại không chính xác', variant: 'error' });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bảo mật & Phiên đăng nhập"
        description="Đổi mật khẩu sẽ tự động thu hồi các phiên làm việc trên thiết bị khác."
        actions={
          <Button variant="danger" onClick={() => setConfirmLogoutAll(true)}>
            <LogOut className="h-4 w-4" />
            Đăng xuất khỏi tất cả thiết bị
          </Button>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-sm font-semibold">Đổi mật khẩu</h2>
            </div>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onChangePassword)} className="space-y-4">
              <FormField label="Mật khẩu hiện tại" error={errors.current_password?.message} required>
                <Input type="password" {...register('current_password')} />
              </FormField>

              <FormField label="Mật khẩu mới" error={errors.new_password?.message} required>
                <Input type="password" placeholder="Tối thiểu 12 ký tự" {...register('new_password')} />
              </FormField>

              <div className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-500">Độ mạnh mật khẩu</span>
                  <span className="font-medium">{strength.label}</span>
                </div>
                <div className="grid grid-cols-4 gap-1.5">
                  {[1, 2, 3, 4].map((step) => (
                    <div
                      key={step}
                      className={`h-1.5 rounded-full ${
                        strength.score >= step
                          ? strength.score >= 3
                            ? 'bg-emerald-500'
                            : 'bg-amber-500'
                          : 'bg-slate-200 dark:bg-slate-800'
                      }`}
                    />
                  ))}
                </div>
              </div>

              <FormField label="Xác nhận mật khẩu mới" error={errors.confirm_password?.message} required>
                <Input type="password" {...register('confirm_password')} />
              </FormField>

              <Button type="submit" loading={isSubmitting}>
                Cập nhật mật khẩu
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Laptop className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-sm font-semibold">Phiên đăng nhập đang hoạt động ({sessions.length})</h2>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {sessions.length === 0 ? (
              <p className="text-sm text-slate-500">Không có phiên hoạt động nào khác.</p>
            ) : (
              sessions.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                        {s.user_agent || 'Trình duyệt Web'}
                      </p>
                      {s.is_current && (
                        <span className="rounded bg-emerald-50 dark:bg-emerald-950/60 px-1.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                          Phiên hiện tại
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                      IP: {s.ip_address || '—'} · Hoạt động: {formatDateTimeVN(s.last_seen_at || s.created_at)}
                    </p>
                  </div>
                  {!s.is_current && (
                    <Button
                      variant="outline"
                      size="sm"
                      loading={revokeMutation.isPending}
                      onClick={() => revokeMutation.mutate(s.id)}
                    >
                      Thu hồi
                    </Button>
                  )}
                </div>
              ))
            )}
            <div className="rounded-lg bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 p-3 text-xs text-slate-500 dark:text-slate-400 flex items-start gap-2">
              <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                Access Token chỉ lưu trong bộ nhớ phiên hiện tại (in-memory), không lưu tại localStorage.
              </span>
            </div>
          </CardContent>
        </Card>
      </div>

      <ConfirmDialog
        open={confirmLogoutAll}
        onOpenChange={setConfirmLogoutAll}
        title="Đăng xuất tất cả thiết bị?"
        description="Toàn bộ phiên làm việc hiện tại và các thiết bị khác sẽ bị thu hồi ngay lập tức."
        variant="danger"
        confirmLabel="Đăng xuất tất cả"
        onConfirm={async () => {
          await logoutAll();
          setConfirmLogoutAll(false);
          navigate('/login', { replace: true });
        }}
      />
    </div>
  );
}
