import React, { useState } from 'react';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useQuery } from '@tanstack/react-query';
import { internshipsApi, type EnrichedPlacement } from '../../features/internships/api';
import { formatDateVN, formatScore } from '../../lib/format';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';

export function FacultyPlacementsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const { data: response, error, isFetching } = useQuery({
    queryKey: ['placements', 'faculty', page, search],
    queryFn: () => internshipsApi.placementPage('faculty', { page, page_size: 20, search }),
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
        description="Mỗi sinh viên chỉ có tối đa 1 Placement ACTIVE trong một đợt học phần."
      />

      <DataTable
        data={placements}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên, mã SV, tên doanh nghiệp..."
        pageSize={20}
        server={{ page, total: response?.meta?.total ?? 0, search, sortKey: null, sortDir: 'asc', isLoading: isFetching, error: error ? extractApiErrorMessage(error) : null, onPageChange: setPage, onSearchChange: (value) => { setSearch(value); setPage(1); }, onSortChange: () => {} }}
      />
    </div>
  );
}
