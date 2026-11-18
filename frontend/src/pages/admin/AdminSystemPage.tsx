import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Database, HardDrive, Server } from 'lucide-react';
import { adminApi } from '../../features/admin/api';
import { formatDateTimeVN } from '../../lib/format';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Card, CardContent, CardHeader } from '../../components/ui/card';

export function AdminSystemPage() {
  const { data } = useQuery({
    queryKey: ['admin-system-health'],
    queryFn: () => adminApi.getSystemHealth(),
  });

  const services = data?.services ?? [];
  const backups = data?.backups ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Giám sát hạ tầng & Sao lưu dữ liệu"
        description="Kiểm tra tình trạng các dịch vụ nền (API, PostgreSQL, MinIO, Worker) và lịch sử sao lưu định kỳ."
      />

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {services.map((s) => (
          <Card key={s.name}>
            <CardContent className="p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-sm flex items-center gap-1.5">
                  <Server className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                  {s.name}
                </span>
                <StatusBadge status="ACTIVE" customLabel={s.status} />
              </div>
              <p className="text-slate-500 tabular-nums">
                {s.uptime ? `Uptime: ${s.uptime}` : ''}
                {s.latency_ms !== undefined ? ` · ${s.latency_ms}ms` : ''}
                {s.connections ? `Kết nối: ${s.connections}` : ''}
                {s.usage ? `Dung lượng: ${s.usage}` : ''}
                {s.jobs_ok !== undefined ? `Tác vụ thành công: ${s.jobs_ok}` : ''}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <h2 className="text-sm font-semibold">Bản sao lưu dữ liệu gần đây ({backups.length})</h2>
          </div>
        </CardHeader>
        <CardContent className="space-y-2.5">
          {backups.map((b) => (
            <div
              key={b.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 px-4 py-3 text-xs"
            >
              <div className="flex items-center gap-2.5">
                <HardDrive className="h-4 w-4 text-slate-400" />
                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100">{b.type}</p>
                  <p className="text-slate-500 tabular-nums">
                    {formatDateTimeVN(b.created_at)} · {b.size}
                  </p>
                </div>
              </div>
              <StatusBadge
                status={b.verified ? 'VERIFIED' : 'PENDING'}
                customLabel={b.verified ? 'Đã kiểm tra phục hồi' : 'Chờ kiểm tra'}
              />
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
