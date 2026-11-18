import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Briefcase, ClipboardCheck, Clock, ShieldCheck, Users } from 'lucide-react';
import { notificationsApi } from '../../features/notifications/api';
import { useAuth } from '../../features/auth/auth-context';
import { formatDateVN } from '../../lib/format';
import type { EnterprisePartnership } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatCard } from '../../components/common/StatCard';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';

interface EnterpriseDashboardPayload {
  partnership: EnterprisePartnership | null;
  stats: {
    published_postings: number;
    new_applicants: number;
    reserved_waiting: number;
    active_interns: number;
    pending_evaluations: number;
  };
}

export function EnterpriseDashboardPage() {
  const { me } = useAuth();
  const { data } = useQuery({
    queryKey: ['dashboard', 'ENTERPRISE', me?.user.id],
    queryFn: () => notificationsApi.getDashboard<EnterpriseDashboardPayload>('ENTERPRISE'),
  });

  const partnership = data?.partnership;
  const stats = data?.stats;

  return (
    <div className="space-y-6">
      <PageHeader
        title={me?.enterprise_profile?.enterprise_name || 'Cổng Doanh nghiệp liên kết'}
        description="Quản lý tin tuyển dụng thực tập, xét duyệt CV ứng viên theo tin và chấm điểm đánh giá cuối kỳ."
        actions={
          <div className="flex gap-2">
            <Link to="/enterprise/postings">
              <Button variant="outline">Quản lý tin tuyển</Button>
            </Link>
            <Link to="/enterprise/applicants">
              <Button>Xét duyệt ứng viên</Button>
            </Link>
          </div>
        }
      />

      {partnership && (
        <Card>
          <CardContent className="p-4 flex flex-wrap items-center justify-between gap-4 text-sm">
            <div className="flex items-center gap-3">
              <div className="rounded-lg bg-emerald-50 dark:bg-emerald-950/60 p-2 text-emerald-600 dark:text-emerald-400">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <p className="font-semibold">
                  Thỏa thuận hợp tác: {partnership.reference_no}
                </p>
                <p className="text-xs text-slate-500 tabular-nums">
                  Hiệu lực: {formatDateVN(partnership.valid_from)} – {formatDateVN(partnership.valid_to)}
                </p>
              </div>
            </div>
            <StatusBadge status={partnership.status} />
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard
          label="Tin đang mở"
          value={stats?.published_postings ?? 0}
          icon={<Briefcase className="h-4 w-4" />}
        />
        <StatCard
          label="Ứng viên mới"
          value={stats?.new_applicants ?? 0}
          icon={<Users className="h-4 w-4" />}
        />
        <StatCard
          label="Offer chờ SV (72h)"
          value={stats?.reserved_waiting ?? 0}
          icon={<Clock className="h-4 w-4" />}
        />
        <StatCard
          label="SV đang thực tập"
          value={stats?.active_interns ?? 0}
          icon={<ShieldCheck className="h-4 w-4" />}
        />
        <StatCard
          label="Chờ đánh giá cuối kỳ"
          value={stats?.pending_evaluations ?? 0}
          icon={<ClipboardCheck className="h-4 w-4" />}
        />
      </div>
    </div>
  );
}
