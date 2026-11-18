import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { AlertCircle, CheckCircle2, KeyRound } from 'lucide-react';
import { resetPasswordSchema, type ResetPasswordValues } from '../../lib/validators';
import { evaluatePasswordStrength } from '../../lib/business-rules';
import { authApi } from '../../features/auth/api';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get('token') || '';
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<ResetPasswordValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { new_password: '', confirm_password: '' },
  });

  const pwd = watch('new_password') || '';
  const strength = evaluatePasswordStrength(pwd);

  const onSubmit = async (values: ResetPasswordValues) => {
    setErrorMsg(null);
    if (!token) {
      setErrorMsg('Thiếu mã xác thực đặt lại mật khẩu. Vui lòng yêu cầu liên kết mới.');
      return;
    }
    try {
      await authApi.resetPassword({
        token,
        new_password: values.new_password,
        confirm_password: values.confirm_password,
      });
      setDone(true);
      setTimeout(() => navigate('/login', { replace: true }), 1800);
    } catch {
      setErrorMsg('Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.');
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-center bg-slate-50 dark:bg-slate-950 px-4 py-10">
      <div className="mx-auto w-full max-w-md">
        <Card>
          <CardContent className="p-6 space-y-5">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-400">
                <KeyRound className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-semibold">Đặt lại mật khẩu mới</h1>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Mật khẩu tối thiểu 12 ký tự, gồm chữ hoa, thường, số và ký tự đặc biệt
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
                  Đặt lại mật khẩu thành công
                </div>
                <p className="text-xs">Đang chuyển về trang đăng nhập...</p>
                <Link to="/login" className="text-xs font-semibold underline">
                  Đăng nhập ngay
                </Link>
              </div>
            ) : (
              <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
                <FormField label="Mật khẩu mới" error={errors.new_password?.message} required>
                  <Input type="password" placeholder="Tối thiểu 12 ký tự" {...register('new_password')} />
                </FormField>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-500 dark:text-slate-400">Độ mạnh mật khẩu</span>
                    <span className="font-medium text-slate-700 dark:text-slate-200">
                      {strength.label}
                    </span>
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
                  label="Xác nhận mật khẩu mới"
                  error={errors.confirm_password?.message}
                  required
                >
                  <Input
                    type="password"
                    placeholder="Nhập lại mật khẩu mới"
                    {...register('confirm_password')}
                  />
                </FormField>

                <Button type="submit" className="w-full" loading={isSubmitting}>
                  Cập nhật mật khẩu
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
