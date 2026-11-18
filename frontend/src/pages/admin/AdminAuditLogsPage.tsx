import React, { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { adminApi } from '../../features/admin/api';
import { formatDateTimeVN } from '../../lib/format';
import type { AuditLog } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { useServerTable } from '../../hooks/use-server-table';
import { extractApiErrorMessage } from '../../lib/api-client';

export function AdminAuditLogsPage() {
  const [selected, setSelected] = useState<AuditLog | null>(null);
  const table = useServerTable();

  const logsQuery = useQuery({
    queryKey: ['admin-audit-logs', table.params],
    queryFn: () => adminApi.listAuditLogs(table.params),
    placeholderData: keepPreviousData,
  });
  const logs = logsQuery.data?.data ?? [];

  const columns: DataColumn<AuditLog>[] = [
    {
      key: 'created_at',
      header: 'Thời gian',
      sortable: true,
      render: (r) => <span className="text-xs tabular-nums">{formatDateTimeVN(r.created_at)}</span>,
    },
    {
      key: 'actor_name',
      header: 'Người thực hiện',
      render: (r) => <span className="text-xs font-medium">{r.actor_name}</span>,
    },
    {
      key: 'action',
      header: 'Hành động',
      render: (r) => (
        <span className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 font-mono text-[11px]">
          {r.action}
        </span>
      ),
    },
    {
      key: 'entity',
      header: 'Đối tượng',
      render: (r) => (
        <span className="text-xs text-slate-600 dark:text-slate-300">
          {r.entity} ({r.entity_id ?? '—'})
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Dấu vết JSON',
      align: 'right',
      render: (r) => (
        <Button size="sm" variant="outline" onClick={() => setSelected(r)}>
          Xem Diff
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nhật ký kiểm toán hệ thống (Audit Logs)"
        description="Ghi nhận bất biến toàn bộ thay đổi trạng thái, phân quyền, khóa điểm và thao tác bảo mật."
      />

      <DataTable
        data={logs}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm hành động, đối tượng, người thực hiện..."
        exportFileName="audit-logs.csv"
        pageSize={table.pageSize}
        server={{ ...table, total: logsQuery.data?.meta?.total ?? 0, isLoading: logsQuery.isPending || logsQuery.isPlaceholderData, error: logsQuery.isError ? extractApiErrorMessage(logsQuery.error) : null }}
      />

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Chi tiết Audit: ${selected?.action ?? ''}`}
        subtitle={selected ? `${selected.actor_name} · ${formatDateTimeVN(selected.created_at)}` : ''}
      >
        {selected && (
          <div className="space-y-4 text-xs">
            <div className="space-y-1">
              <p className="font-semibold text-slate-500">Trước thay đổi (before_json)</p>
              <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 text-slate-100 font-mono">
                {JSON.stringify(selected.before_json, null, 2)}
              </pre>
            </div>
            <div className="space-y-1">
              <p className="font-semibold text-slate-500">Sau thay đổi (after_json)</p>
              <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 text-slate-100 font-mono">
                {JSON.stringify(selected.after_json, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
