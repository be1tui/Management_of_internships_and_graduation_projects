import React, { useState } from 'react';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { internshipsApi, type EnrichedPlacement } from '../../features/internships/api';
import type { InternshipApplication } from '../../types';
import { formatDateTimeVN, formatDateVN, formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { OfferingFilterBar, useOfferingFilter } from '../../components/common/OfferingFilterBar';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';

export function FacultyPlacementsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const {
    offeringId,
    setOfferingId,
    includeArchived,
    setIncludeArchived,
    offerings,
    isReadOnly,
  } = useOfferingFilter();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [confirmTarget, setConfirmTarget] = useState<InternshipApplication | null>(null);

  const {
    data: pendingApps = [],
    isLoading: isPendingAppsLoading,
    error: pendingAppsError,
  } = useQuery({
    queryKey: ['applications', 'faculty', 'STUDENT_CONFIRMED'],
    queryFn: () =>
      internshipsApi.listApplications({
        scope: 'faculty',
        status: 'STUDENT_CONFIRMED',
        page_size: 100,
      }),
  });

  const confirmMutation = useMutation({
    mutationFn: (app: InternshipApplication) =>
      internshipsApi.facultyConfirmApplication(app.id, {
        reason: 'Khoa xác nhận tiếp nhận thực tập đối tác',
        expected_row_version: app.row_version,
      }),
    onSuccess: (updated) => {
      toast({
        title: `Đã xác nhận phân công thực tập cho ${updated.student_name}`,
        variant: 'success',
      });
      setConfirmTarget(null);
      queryClient.invalidateQueries({ queryKey: ['applications', 'faculty'] });
      queryClient.invalidateQueries({ queryKey: ['placements', 'faculty'] });
    },
    onError: (err) => {
      toast({
        title: 'Không thể xác nhận phân công thực tập',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const { data: response, error, isFetching } = useQuery({
    queryKey: ['placements', 'faculty', page, search, offeringId, includeArchived],
    queryFn: () =>
      internshipsApi.placementPage('faculty', {
        page,
        page_size: 20,
        search,
        offering_id: offeringId || undefined,
        include_archived: includeArchived || undefined,
      }),
  });
  const placements = response?.data ?? [];

  const columns: DataColumn<EnrichedPlacement>[] = [
    {
      key: 'student_name',
      header: 'Sinh viên',
      render: (r) => (
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.student_name}</p>
          <p className="text-xs text-slate-500">
            {r.student_code} · {r.class_code}
          </p>
        </div>
      ),
    },
    {
      key: 'enterprise_name',
      header: 'Đơn vị thực tập',
      render: (r) => (
        <div>
          <p className="font-medium">{r.enterprise_name}</p>
          <p className="text-xs text-slate-500">
            {r.source === 'PARTNER' ? 'Đối tác liên kết' : 'DN tự tìm'} · {r.position_name}
          </p>
        </div>
      ),
    },
    {
      key: 'period',
      header: 'Thời gian',
      render: (r) => (
        <span className="text-xs tabular-nums">
          {formatDateVN(r.start_date)} – {formatDateVN(r.end_date)}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Trạng thái Placement',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'grade',
      header: 'Điểm TT',
      align: 'right',
      render: (r) => (
        <span className="text-xs font-semibold tabular-nums">
          {formatScore(r.internship_grade?.score)}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Danh sách đơn vị thực tập (Placements)"
        description="Xác nhận các đơn thực tập đối tác sinh viên đã đồng ý và theo dõi vị trí thực tập đang hoạt động."
      />

      <OfferingFilterBar
        offeringId={offeringId}
        onOfferingChange={(id) => {
          setOfferingId(id);
          setPage(1);
        }}
        includeArchived={includeArchived}
        onIncludeArchivedChange={(checked) => {
          setIncludeArchived(checked);
          setPage(1);
        }}
        offerings={offerings}
        isReadOnly={isReadOnly}
      />

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Đơn thực tập đối tác chờ Khoa xác nhận ({pendingApps.length})
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Khi sinh viên xác nhận tiếp nhận từ doanh nghiệp đối tác (STUDENT_CONFIRMED), Khoa cần xác nhận để tạo Placement ACTIVE.
            </p>
          </div>
        </CardHeader>
        <CardContent>
          {pendingAppsError ? (
            <p className="text-sm text-rose-600">
              Không tải được danh sách chờ xác nhận: {extractApiErrorMessage(pendingAppsError)}
            </p>
          ) : isPendingAppsLoading ? (
            <p className="text-sm text-slate-500">Đang tải danh sách đơn chờ xác nhận...</p>
          ) : pendingApps.length === 0 ? (
            <p className="text-sm text-slate-500">
              Hiện không có đơn thực tập đối tác nào đang chờ Khoa xác nhận.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                    <th className="py-2 pr-4 font-medium">Sinh viên</th>
                    <th className="py-2 pr-4 font-medium">Doanh nghiệp / Vị trí</th>
                    <th className="py-2 pr-4 font-medium">SV xác nhận lúc</th>
                    <th className="py-2 pr-4 font-medium">Trạng thái</th>
                    <th className="py-2 text-right font-medium">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {pendingApps.map((app) => (
                    <tr key={app.id}>
                      <td className="py-3 pr-4">
                        <p className="font-medium text-slate-900 dark:text-slate-100">
                          {app.student_name}
                        </p>
                        <p className="text-xs text-slate-500">
                          {app.student_code} · {app.class_code}
                        </p>
                      </td>
                      <td className="py-3 pr-4">
                        <p className="font-medium text-slate-900 dark:text-slate-100">
                          {app.enterprise_name}
                        </p>
                        <p className="text-xs text-slate-500">{app.posting_title}</p>
                      </td>
                      <td className="py-3 pr-4 text-xs tabular-nums text-slate-600 dark:text-slate-300">
                        {formatDateTimeVN(app.student_confirmed_at)}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={app.status} />
                      </td>
                      <td className="py-3 text-right">
                        <Button
                          size="sm"
                          onClick={() => setConfirmTarget(app)}
                          disabled={isReadOnly || confirmMutation.isPending}
                        >
                          <CheckCircle2 className="mr-1.5 h-4 w-4" />
                          Xác nhận phân công
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <DataTable
        data={placements}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên, mã SV, tên doanh nghiệp..."
        pageSize={20}
        server={{ page, total: response?.meta?.total ?? 0, search, sortKey: null, sortDir: 'asc', isLoading: isFetching, error: error ? extractApiErrorMessage(error) : null, onPageChange: setPage, onSearchChange: (value) => { setSearch(value); setPage(1); }, onSortChange: () => {} }}
      />

      <ConfirmDialog
        open={Boolean(confirmTarget)}
        onOpenChange={(open) => {
          if (!open) setConfirmTarget(null);
        }}
        title="Xác nhận phân công thực tập đối tác"
        description={
          confirmTarget
            ? `Xác nhận tiếp nhận thực tập cho sinh viên ${confirmTarget.student_name} (${confirmTarget.student_code}) tại ${confirmTarget.enterprise_name}? Hệ thống sẽ tạo Placement ACTIVE.`
            : ''
        }
        confirmLabel="Xác nhận phân công"
        loading={confirmMutation.isPending}
        onConfirm={() => {
          if (confirmTarget) confirmMutation.mutate(confirmTarget);
        }}
      />
    </div>
  );
}
