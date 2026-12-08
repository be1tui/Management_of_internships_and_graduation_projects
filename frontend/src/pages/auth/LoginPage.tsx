import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { AlertCircle, Eye, EyeOff, GraduationCap } from 'lucide-react';
import { loginSchema, type LoginFormValues } from '../../lib/validators';
import { useAuth } from '../../features/auth/auth-context';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { identifier: '', password: '' },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      const result = await login(values.identifier, values.password);
      if (result.needsRoleSelection) {
        navigate('/select-role', { replace: true });
      } else {
        navigate(result.defaultPath, { replace: true });
      }
    } catch {
      // BR-32: Luôn hiển thị thông báo chung chung, không tiết lộ tài khoản tồn tại
      setServerError('Thông tin đăng nhập không hợp lệ');
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-center bg-slate-50 dark:bg-slate-950 px-4 py-10">
      <div className="mx-auto w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
            <GraduationCap className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Hệ thống Quản lý Thực tập & ĐATN
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Đăng nhập bằng tài khoản nội bộ được cấp bởi Nhà trường
          </p>
        </div>

        <Card>
          <CardContent className="p-6 space-y-5">
            {serverError && (
              <div
                role="alert"
                className="flex items-center gap-2 rounded-lg border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/50 px-3.5 py-2.5 text-sm text-rose-700 dark:text-rose-300"
              >
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{serverError}</span>
              </div>
            )}

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <FormField
                label="Email hoặc tên đăng nhập"
                htmlFor="identifier"
                error={errors.identifier?.message}
                required
              >
                <Input
                  id="identifier"
                  autoComplete="username"
                  placeholder="vd: sv20260001 hoặc email@hust.edu.vn"
                  {...register('identifier')}
                />
              </FormField>

              <FormField
                label="Mật khẩu"
                htmlFor="password"
                error={errors.password?.message}
                required
              >
                <div className="relative">
                  <Input
                    id="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    placeholder="Nhập mật khẩu"
                    className="pr-10"
                    {...register('password')}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </FormField>

              <div className="flex items-center justify-between text-xs">
                <Link
                  to="/forgot-password"
                  className="font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  Quên mật khẩu?
                </Link>
                {/* <Link
                  to="/account/activate"
                  className="text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:underline"
                >
                Kích hoạt qua lời mời
                </Link> */}
              </div>

              <Button type="submit" className="w-full" loading={isSubmitting}>
                Đăng nhập hệ thống
              </Button>
            </form>

            <p className="border-t border-slate-100 dark:border-slate-800 pt-4 text-center text-xs text-slate-500 dark:text-slate-400">
              
            </p>
          </CardContent>
        </Card>

      </div>
    </div>
  );
}
