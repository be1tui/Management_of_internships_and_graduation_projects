import React, { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as Dialog from '@radix-ui/react-dialog';
import { Lock, Mail, Save, X } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { authApi } from '../../features/auth/api';
import { profileSchema, type ProfileValues } from '../../lib/validators';
import { classifyGpaTier, formatGpa } from '../../lib/business-rules';
import { useToast } from '../../hooks/use-toast';
import { useUnsavedWarning } from '../../hooks/use-unsaved-warning';
import { PageHeader } from '../../components/common/PageHeader';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Textarea } from '../../components/ui/input';

export function ProfilePage() {
  const { me, refreshMe } = useAuth();
  const { toast } = useToast();
  const [emailModalOpen, setEmailModalOpen] = useState(false);
  const [newEmail, setNewEmail] = useState('');
  const [emailBusy, setEmailBusy] = useState(false);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      phone: me?.user.phone ?? '',
      alternate_email: me?.user.alternate_email ?? '',
      contact_address: me?.user.contact_address ?? '',
      bio: me?.user.bio ?? '',
      skills: me?.student_profile?.skills ?? '',
    },
  });

  useUnsavedWarning(isDirty);

  useEffect(() => {
    if (me) {
      reset({
        phone: me.user.phone ?? '',
        alternate_email: me.user.alternate_email ?? '',
        contact_address: me.user.contact_address ?? '',
        bio: me.user.bio ?? '',
        skills: me.student_profile?.skills ?? '',
      });
    }
  }, [me, reset]);

  const onSubmit = async (values: ProfileValues) => {
    try {
      await authApi.updateMe(values);
      await refreshMe();
      toast({ title: 'Đã lưu hồ sơ cá nhân', variant: 'success' });
    } catch {
      toast({ title: 'Không thể cập nhật hồ sơ', variant: 'error' });
    }
  };

  const handleRequestEmailChange = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newEmail.trim()) return;
    setEmailBusy(true);
    try {
      const res = await authApi.requestEmailChange(newEmail.trim());
      toast({ title: 'Đã gửi yêu cầu đổi email', description: res.message, variant: 'success' });
      setEmailModalOpen(false);
      setNewEmail('');
    } catch {
      toast({ title: 'Không thể gửi yêu cầu đổi email', variant: 'error' });
    } finally {
      setEmailBusy(false);
    }
  };

  if (!me) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ cá nhân"
        description="Các trường học vụ do Nhà trường quản lý ở chế độ chỉ đọc; bạn chỉ có thể cập nhật thông tin liên hệ và kỹ năng."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <h2 className="text-sm font-semibold">Thông tin định danh & Học vụ</h2>
          </CardHeader>
          <CardContent className="space-y-4">
            <FormField label="Họ và tên" readOnlyLocked>
              <Input value={me.user.full_name} disabled />
            </FormField>
            <FormField label="Tên đăng nhập" readOnlyLocked>
              <Input value={me.user.username} disabled />
            </FormField>
            <FormField label="Email chính" readOnlyLocked>
              <div className="flex gap-2">
                <Input value={me.user.email} disabled />
                <Button variant="outline" size="sm" onClick={() => setEmailModalOpen(true)}>
                  <Mail className="h-3.5 w-3.5" />
                  Đổi
                </Button>
              </div>
            </FormField>

            {me.student_profile && (
              <>
                <FormField label="Mã sinh viên" readOnlyLocked>
                  <Input value={me.student_profile.student_code} disabled />
                </FormField>
                <FormField label="Lớp / Khoa" readOnlyLocked>
                  <Input
                    value={`${me.student_profile.class_code} · ${me.student_profile.faculty_name}`}
                    disabled
                  />
                </FormField>
                <FormField label="Chương trình đào tạo" readOnlyLocked>
                  <Input value={me.student_profile.program_name} disabled />
                </FormField>
                <FormField label="GPA tích lũy (thang 4.0)" readOnlyLocked>
                  <Input
                    value={
                      me.student_profile.gpa != null
                        ? `${formatGpa(me.student_profile.gpa)} / 4.00 (${classifyGpaTier(me.student_profile.gpa)})`
                        : 'Chưa cập nhật'
                    }
                    disabled
                  />
                </FormField>
              </>
            )}

            {me.staff_profile && (
              <>
                <FormField label="Mã cán bộ" readOnlyLocked>
                  <Input value={me.staff_profile.staff_code} disabled />
                </FormField>
                <FormField label="Đơn vị / Khoa" readOnlyLocked>
                  <Input value={me.staff_profile.faculty_name} disabled />
                </FormField>
                <FormField label="Học hàm / Học vị" readOnlyLocked>
                  <Input value={me.staff_profile.title ?? 'Giảng viên'} disabled />
                </FormField>
              </>
            )}

            {me.enterprise_profile && (
              <>
                <FormField label="Doanh nghiệp liên kết" readOnlyLocked>
                  <Input value={me.enterprise_profile.enterprise_name} disabled />
                </FormField>
                <FormField label="Mã số thuế" readOnlyLocked>
                  <Input value={me.enterprise_profile.tax_code ?? '—'} disabled />
                </FormField>
              </>
            )}

            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 p-3 text-xs text-slate-500 dark:text-slate-400 flex items-start gap-2">
              <Lock className="h-3.5 w-3.5 mt-0.5 shrink-0" />
              <span>
                Vai trò, mã số, lớp và điểm số được khóa chỉnh sửa phía giao diện và chỉ do Phòng Đào tạo / Quản trị cấp phép cập nhật.
              </span>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <h2 className="text-sm font-semibold">Thông tin liên hệ được phép cập nhật</h2>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <FormField label="Số điện thoại" error={errors.phone?.message}>
                  <Input placeholder="vd: 0912345678" {...register('phone')} />
                </FormField>
                <FormField
                  label="Email liên hệ phụ"
                  error={errors.alternate_email?.message}
                  hint="Dùng nhận bản sao thông báo khẩn"
                >
                  <Input placeholder="vd: personal@gmail.com" {...register('alternate_email')} />
                </FormField>
              </div>

              <FormField label="Địa chỉ liên hệ" error={errors.contact_address?.message}>
                <Input placeholder="Quận/Huyện, Tỉnh/Thành phố" {...register('contact_address')} />
              </FormField>

              {me.student_profile && (
                <FormField
                  label="Kỹ năng chuyên môn"
                  error={errors.skills?.message}
                  hint="Phân cách bằng dấu phẩy (vd: React, TypeScript, FastAPI, PostgreSQL)"
                >
                  <Input placeholder="React, TypeScript, FastAPI..." {...register('skills')} />
                </FormField>
              )}

              <FormField label="Giới thiệu ngắn" error={errors.bio?.message}>
                <Textarea
                  rows={4}
                  placeholder="Mô tả định hướng nghề nghiệp, kinh nghiệm hoặc lĩnh vực quan tâm..."
                  {...register('bio')}
                />
              </FormField>

              <div className="flex items-center justify-end gap-3 pt-2">
                <Button type="submit" loading={isSubmitting} disabled={!isDirty}>
                  <Save className="h-4 w-4" />
                  Lưu thay đổi
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>

      <Dialog.Root open={emailModalOpen} onOpenChange={setEmailModalOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <div>
                <Dialog.Title className="text-base font-semibold">Yêu cầu đổi email chính</Dialog.Title>
                <Dialog.Description className="mt-1 text-xs text-slate-500">
                  Hệ thống sẽ gửi liên kết xác minh tới email mới và cảnh báo bảo mật tới email cũ.
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400 hover:text-slate-700">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <form onSubmit={handleRequestEmailChange} className="mt-4 space-y-4">
              <FormField label="Email mới" required>
                <Input
                  type="email"
                  required
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  placeholder="new.email@domain.vn"
                />
              </FormField>
              <div className="flex justify-end gap-2">
                <Dialog.Close asChild>
                  <Button variant="outline">Hủy</Button>
                </Dialog.Close>
                <Button type="submit" loading={emailBusy}>
                  Gửi liên kết xác minh
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
