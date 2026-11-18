import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Building2, ShieldCheck } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { internshipsApi } from '../../features/internships/api';
import { formatDateVN } from '../../lib/format';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { FilePreview } from '../../components/files/FilePreview';
import { Card, CardContent, CardHeader } from '../../components/ui/card';

export function EnterpriseProfilePage() {
  const { me } = useAuth();
  const { data: partnerships = [] } = useQuery({
    queryKey: ['partnerships'],
    queryFn: () => internshipsApi.listPartnerships(),
  });

  const myPartnership =
    partnerships.find((p) => p.enterprise_id === me?.enterprise_profile?.enterprise_id) ??
    partnerships[0];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ Doanh nghiệp & Hợp tác"
        description="Chỉ doanh nghiệp có trạng thái hợp tác ACTIVE mới được phép đăng tin tuyển dụng và xem CV ứng viên."
      />

      {myPartnership && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <Building2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <h2 className="text-sm font-semibold">Thông tin pháp lý</h2>
              </div>
              <StatusBadge status={myPartnership.status} />
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div>
                <p className="text-xs text-slate-500">Tên pháp lý</p>
                <p className="font-semibold">{myPartnership.enterprise_name}</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="text-xs text-slate-500">Mã số thuế</p>
                  <p className="font-mono text-xs mt-0.5">{myPartnership.tax_code ?? '—'}</p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">Người đại diện liên hệ</p>
                  <p className="text-xs mt-0.5">{myPartnership.contact_person ?? '—'}</p>
                </div>
              </div>
              <div>
                <p className="text-xs text-slate-500">Địa chỉ</p>
                <p className="text-xs mt-0.5">{myPartnership.address}</p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                <h2 className="text-sm font-semibold">Thỏa thuận hợp tác (MOU)</h2>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <p className="text-slate-500">Số văn bản</p>
                  <p className="font-semibold mt-0.5">{myPartnership.reference_no}</p>
                </div>
                <div>
                  <p className="text-slate-500">Thời hạn hiệu lực</p>
                  <p className="font-semibold mt-0.5 tabular-nums">
                    {formatDateVN(myPartnership.valid_from)} – {formatDateVN(myPartnership.valid_to)}
                  </p>
                </div>
              </div>
              {myPartnership.document_name && (
                <FilePreview fileName={myPartnership.document_name} />
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
