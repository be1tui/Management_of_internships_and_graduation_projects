import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { AlertCircle, CheckCircle2, ShieldCheck } from 'lucide-react';
import { activateAccountSchema, type ActivateAccountValues } from '../../lib/validators';
import { evaluatePasswordStrength } from '../../lib/business-rules';
import { authApi } from '../../features/auth/api';
import { internshipsApi } from '../../features/internships/api';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function ActivateAccountPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get('token') || '';
  const mode = params.get('mode');
  const isEmailChange = mode === 'change-email';
  const isEnterpriseActivate = mode === 'enterprise-activate';
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<ActivateAccountValues>({
    resolver: zodResolver(activateAccountSchema),
    defaultValues: { new_password: '', confirm_password: '', accept_terms: false },
  });

  const pwd = watch('new_password') || '';
  const strength = evaluatePasswordStrength(pwd);

  const onSubmit = async (values: ActivateAccountValues) => {
    setErrorMsg(null);
    try {
      if (!token) throw new Error('Thiếu mã xác thực');
      if (isEmailChange) await authApi.confirmEmailChange(token);
      else if (isEnterpriseActivate) await internshipsApi.activateEnterpriseMember(token);
      else await authApi.acceptInvitation({ token, new_password: values.new_password });
      setDone(true);
      setTimeout(() => navigate('/login', { replace: true }), 1800);
    } catch {
      setErrorMsg('Lời mời kích hoạt không hợp lệ hoặc đã hết hạn.');
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-center bg-slate-50 dark:bg-slate-950 px-4 py-10">
      <div className="mx-auto w-full max-w-md">
        <Card>
          <CardContent className="p-6 space-y-5">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-400">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-semibold">Kích hoạt tài khoản qua lời mời</h1>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Thiết lập mật khẩu lần đầu cho tài khoản doanh nghiệp / giảng viên được mời
                </p>
              </div>
            </div>

            {errorMsg && (
              <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 dark:border-rose-900 dark:bg-rose-950/50 p-3 text-sm text-rose-700 dark:text-rose-300">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}

            {done ? (
              <div className="space-y-3 rounded-lg border border-emerald-200 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950/50 p-4 text-sm text-emerald-800 dark:text-emerald-300">
                <div className="flex items-center gap-2 font-medium">
                  <CheckCircle2 className="h-4 w-4" />
                  {isEmailChange
                    ? 'Đã xác minh email mới'
                    : isEnterpriseActivate
                      ? 'Đã kích hoạt quyền thành viên doanh nghiệp'
                      : 'Kích hoạt tài khoản thành công'}
                </div>
                <p className="text-xs">Bạn có thể đăng nhập ngay bây giờ.</p>
                <Link to="/login" className="text-xs font-semibold underline">
                  Đi tới đăng nhập
                </Link>
              </div>
            ) : isEmailChange ? (
              <Button disabled={!token} onClick={() => void onSubmit({ new_password: '', confirm_password: '', accept_terms: true })}>Xác minh email mới</Button>
            ) : isEnterpriseActivate ? (
              <Button disabled={!token} onClick={() => void onSubmit({ new_password: '', confirm_password: '', accept_terms: true })}>
                Xác nhận tham gia doanh nghiệp
              </Button>
            ) : (
              <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
                <div className="rounded-lg bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs text-slate-600 dark:text-slate-300">
                  {token ? 'Liên kết xác thực đã được cung cấp.' : 'Thiếu liên kết xác thực; hãy mở liên kết trong email.'}
                </div>

                <FormField label="Mật khẩu kích hoạt" error={errors.new_password?.message} required>
                  <Input type="password" placeholder="Tối thiểu 12 ký tự" {...register('new_password')} />
                </FormField>

                <div className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-slate-500">Độ mạnh</span>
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

                <FormField
                  label="Xác nhận mật khẩu"
                  error={errors.confirm_password?.message}
                  required
                >
                  <Input
                    type="password"
                    placeholder="Nhập lại mật khẩu"
                    {...register('confirm_password')}
                  />
                </FormField>

                <label className="flex items-start gap-2 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    {...register('accept_terms')}
                    className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                  />
                  <span>
                    Tôi đồng ý với quy chế sử dụng và chính sách bảo mật dữ liệu của Nhà trường.
                  </span>
                </label>
                {errors.accept_terms && (
                  <p className="text-xs text-rose-600">{errors.accept_terms.message}</p>
                )}

                <Button type="submit" className="w-full" loading={isSubmitting}>
                  Kích hoạt tài khoản
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
