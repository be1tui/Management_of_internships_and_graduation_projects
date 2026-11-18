import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowLeft, CheckCircle2, Mail } from 'lucide-react';
import { forgotPasswordSchema, type ForgotPasswordValues } from '../../lib/validators';
import { authApi } from '../../features/auth/api';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function ForgotPasswordPage() {
  const [submittedMessage, setSubmittedMessage] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(0);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotPasswordValues>({
    resolver: zodResolver(forgotPasswordSchema),
    defaultValues: { identifier: '' },
  });

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = window.setInterval(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearInterval(id);
  }, [cooldown]);

  const onSubmit = async (values: ForgotPasswordValues) => {
    try {
      const res = await authApi.forgotPassword(values.identifier);
      setSubmittedMessage(res.message);
    } catch {
      // Luôn giữ phản hồi chung dù có lỗi hay không
      setSubmittedMessage('Chưa xử lý được yêu cầu. Vui lòng thử lại sau.');
    }
    setCooldown(60);
  };

  return (
    <div className="min-h-screen flex flex-col justify-center bg-slate-50 dark:bg-slate-950 px-4 py-10">
      <div className="mx-auto w-full max-w-md space-y-5">
        <Link
          to="/login"
          className="inline-flex items-center gap-1.5 text-sm text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-100"
        >
          <ArrowLeft className="h-4 w-4" />
          Quay lại đăng nhập
        </Link>

        <Card>
          <CardContent className="p-6 space-y-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-400">
                <Mail className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  Khôi phục mật khẩu
                </h1>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Nhập email trường hoặc email doanh nghiệp đã liên kết
                </p>
              </div>
            </div>

            {submittedMessage && (
              <div
                role="status"
                className="flex items-start gap-2.5 rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/50 p-3.5 text-sm text-emerald-800 dark:text-emerald-300"
              >
                <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" />
                <div>
                  <p>{submittedMessage}</p>
                  <p className="mt-1 text-xs opacity-80">
                    Liên kết đặt lại mật khẩu có hiệu lực một lần trong 20 phút.
                  </p>
                </div>
              </div>
            )}

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <FormField
                label="Email công vụ / tên đăng nhập"
                htmlFor="identifier"
                error={errors.identifier?.message}
                required
              >
                <Input
                  id="identifier"
                  placeholder="vd: quan.nm20260001@sis.hust.edu.vn"
                  {...register('identifier')}
                />
              </FormField>

              <Button
                type="submit"
                className="w-full"
                loading={isSubmitting}
                disabled={cooldown > 0}
              >
                {cooldown > 0
                  ? `Gửi lại hướng dẫn sau ${cooldown}s`
                  : 'Gửi hướng dẫn đặt lại mật khẩu'}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
