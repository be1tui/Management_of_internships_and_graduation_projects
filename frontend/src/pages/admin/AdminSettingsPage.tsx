import React, { useState } from 'react';
import { Save } from 'lucide-react';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function AdminSettingsPage() {
  const { toast } = useToast();
  const [offerHours, setOfferHours] = useState('72');
  const [maxFileMb, setMaxFileMb] = useState('30');
  const [minPwdLength, setMinPwdLength] = useState('12');
  const [accessTtlMin, setAccessTtlMin] = useState('15');
  const [refreshTtlDays, setRefreshTtlDays] = useState('7');

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    toast({ title: 'Chưa có API lưu cấu hình hệ thống', description: 'Tham số triển khai hiện được quản lý qua môi trường máy chủ.', variant: 'error' });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cấu hình tham số hệ thống"
        description="Thiết lập chính sách bảo mật phiên, giới hạn tệp tải lên và thời hạn giữ chỗ Offer mặc định."
      />

      <Card className="max-w-2xl">
        <CardHeader>
          <h2 className="text-sm font-semibold">Tham số vận hành & Bảo mật</h2>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSave} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <FormField label="Múi giờ chuẩn hiển thị">
                <Input value="Asia/Ho_Chi_Minh (UTC+7)" disabled />
              </FormField>
              <FormField label="Thời hạn giữ chỗ Offer mặc định (giờ)">
                <Input type="number" value={offerHours} onChange={(e) => setOfferHours(e.target.value)} />
              </FormField>
              <FormField label="Dung lượng tệp tối đa (MB)">
                <Input type="number" value={maxFileMb} onChange={(e) => setMaxFileMb(e.target.value)} />
              </FormField>
              <FormField label="Độ dài mật khẩu tối thiểu">
                <Input
                  type="number"
                  value={minPwdLength}
                  onChange={(e) => setMinPwdLength(e.target.value)}
                />
              </FormField>
              <FormField label="Access Token TTL (phút)">
                <Input
                  type="number"
                  value={accessTtlMin}
                  onChange={(e) => setAccessTtlMin(e.target.value)}
                />
              </FormField>
              <FormField label="Refresh Cookie TTL (ngày)">
                <Input
                  type="number"
                  value={refreshTtlDays}
                  onChange={(e) => setRefreshTtlDays(e.target.value)}
                />
              </FormField>
            </div>
            <div className="flex justify-end">
              <Button type="submit" disabled title="Chưa có API lưu cấu hình hệ thống">
                <Save className="h-4 w-4" />
                Lưu cấu hình
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
