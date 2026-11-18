import React, { useState } from 'react';
import { Monitor, Moon, Sun, Check } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { authApi } from '../../features/auth/api';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';

export function SettingsPage() {
  const { me, theme, applyTheme, refreshMe } = useAuth();
  const { toast } = useToast();
  const [saving, setSaving] = useState(false);

  const [emailNotif, setEmailNotif] = useState(me?.settings.email_notifications ?? true);
  const [securityNotif, setSecurityNotif] = useState(me?.settings.security_notifications ?? true);

  const handleThemeSelect = async (next: 'LIGHT' | 'DARK' | 'SYSTEM') => {
    applyTheme(next);
    try {
      await authApi.updateSettings({ theme: next });
      await refreshMe();
      toast({ title: 'Đã cập nhật giao diện', variant: 'success' });
    } catch {
      applyTheme(me?.settings.theme ?? 'SYSTEM');
      toast({ title: 'Không thể lưu cài đặt giao diện', variant: 'error' });
    }
  };

  const handleSaveNotifs = async () => {
    setSaving(true);
    try {
      await authApi.updateSettings({
        email_notifications: emailNotif,
        security_notifications: securityNotif,
      });
      await refreshMe();
      toast({ title: 'Đã lưu tùy chọn thông báo', variant: 'success' });
    } catch {
      toast({ title: 'Không thể lưu tùy chọn', variant: 'error' });
    } finally {
      setSaving(false);
    }
  };

  const themeOptions: Array<{
    value: 'LIGHT' | 'DARK' | 'SYSTEM';
    label: string;
    icon: React.ComponentType<{ className?: string }>;
  }> = [
    { value: 'LIGHT', label: 'Sáng (Light)', icon: Sun },
    { value: 'DARK', label: 'Tối (Dark)', icon: Moon },
    { value: 'SYSTEM', label: 'Theo hệ thống', icon: Monitor },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cài đặt giao diện & Thông báo"
        description="Tùy chỉnh chế độ hiển thị, múi giờ Việt Nam (UTC+7) và kênh nhận thông báo."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Giao diện & Ngôn ngữ</h2>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-3 gap-2.5">
              {themeOptions.map((opt) => {
                const Icon = opt.icon;
                const active = theme === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => void handleThemeSelect(opt.value)}
                    className={`flex flex-col items-center gap-2 rounded-xl border p-3.5 text-xs font-medium cursor-pointer ${
                      active
                        ? 'border-indigo-600 bg-indigo-50/70 text-indigo-700 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-200'
                        : 'border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{opt.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3 text-xs space-y-1">
              <p>
                <span className="text-slate-500">Ngôn ngữ giao diện:</span>{' '}
                <strong className="text-slate-900 dark:text-slate-100">Tiếng Việt (vi)</strong>
              </p>
              <p>
                <span className="text-slate-500">Múi giờ hiển thị:</span>{' '}
                <strong className="text-slate-900 dark:text-slate-100">Asia/Ho_Chi_Minh (UTC+7)</strong>
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Tùy chọn thông báo</h2>
          </CardHeader>
          <CardContent className="space-y-4">
            <label className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 cursor-pointer">
              <div>
                <p className="text-sm font-medium">Thông báo qua Email</p>
                <p className="text-xs text-slate-500">
                  Nhận email khi có kết quả duyệt đề tài, offer thực tập hoặc công bố điểm
                </p>
              </div>
              <input
                type="checkbox"
                checked={emailNotif}
                onChange={(e) => setEmailNotif(e.target.checked)}
                className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
            </label>

            <label className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 cursor-pointer">
              <div>
                <p className="text-sm font-medium">Cảnh báo bảo mật tài khoản</p>
                <p className="text-xs text-slate-500">
                  Thông báo khi có thay đổi mật khẩu, yêu cầu đổi email hoặc đăng nhập thiết bị mới
                </p>
              </div>
              <input
                type="checkbox"
                checked={securityNotif}
                onChange={(e) => setSecurityNotif(e.target.checked)}
                className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
            </label>

            <label className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 cursor-pointer">
              <div>
                <p className="text-sm font-medium">Nhắc hạn báo cáo tuần Đồ án tốt nghiệp</p>
                <p className="text-xs text-slate-500">
                  Chưa hỗ trợ cấu hình nhắc hạn riêng; không lưu tùy chọn này vào hệ thống.
                </p>
              </div>
              <input
                type="checkbox"
                checked={false}
                disabled
                title="Chưa có cấu hình nhắc hạn trong schema; chưa hỗ trợ lưu tùy chọn này"
                className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
            </label>

            <div className="flex justify-end">
              <Button loading={saving} onClick={() => void handleSaveNotifs()}>
                <Check className="h-4 w-4" />
                Lưu tùy chọn
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
