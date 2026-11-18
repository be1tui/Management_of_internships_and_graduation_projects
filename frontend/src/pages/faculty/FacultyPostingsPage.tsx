import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { internshipsApi } from '../../features/internships/api';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { InternshipPosting } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';

export function FacultyPostingsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [approveTarget, setApproveTarget] = useState<InternshipPosting | null>(null);
  const [rejectTarget, setRejectTarget] = useState<InternshipPosting | null>(null);

  const { data: res } = useQuery({
    queryKey: ['postings', 'faculty'],
    queryFn: () => internshipsApi.listPostings({ scope: 'faculty' }),
  });

  const moderateMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      reason,
    }: {
      id: string;
      decision: 'APPROVE' | 'REJECT';
      reason?: string;
    }) => internshipsApi.moderatePosting(id, { decision, reason }),
    onSuccess: () => {
      toast({ title: 'Đã cập nhật kiểm duyệt tin tuyển', variant: 'success' });
      setApproveTarget(null);
      setRejectTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['postings'] });
    },
  });

  const postings = res?.data ?? [];

  const columns: DataColumn<InternshipPosting>[] = [
    {
      key: 'title',
      header: 'Tin tuyển dụng',
      render: (r) => (
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.title}</p>
          <p className="text-xs text-slate-500">
            {r.enterprise_name} · {r.location} · Chỉ tiêu: {r.quota}
          </p>
        </div>
      ),
    },
    {
      key: 'due_at',
      header: 'Hạn nhận hồ sơ',
      render: (r) => <span className="text-xs tabular-nums">{formatDateVN(r.due_at)}</span>,
    },
    {
      key: 'status',
      header: 'Trạng thái',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: 'Kiểm duyệt',
      align: 'right',
      render: (r) =>
        r.status === 'PENDING_REVIEW' ? (
          <div className="flex justify-end gap-2">
            <Button size="sm" onClick={() => setApproveTarget(r)}>
              Duyệt công bố
            </Button>
            <Button size="sm" variant="danger" onClick={() => setRejectTarget(r)}>
              Từ chối
            </Button>
          </div>
        ) : (
          <span className="text-xs text-slate-400">Đã xử lý</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Kiểm duyệt tin tuyển dụng thực tập"
        description="Tin chỉ hiển thị cho sinh viên sau khi Khoa duyệt công bố (PUBLISHED)."
      />

      <DataTable
        data={postings}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm tiêu đề tin hoặc doanh nghiệp..."
      />

      <ConfirmDialog
        open={Boolean(approveTarget)}
        onOpenChange={(o) => !o && setApproveTarget(null)}
        title="Duyệt công bố tin tuyển dụng?"
        description={`Tin "${approveTarget?.title}" của ${approveTarget?.enterprise_name} sẽ hiển thị ngay cho sinh viên ứng tuyển.`}
        confirmLabel="Công bố tin"
        loading={moderateMutation.isPending}
        onConfirm={() => {
          if (approveTarget) {
            moderateMutation.mutate({ id: approveTarget.id, decision: 'APPROVE' });
          }
        }}
      />

      <ApprovalModal
        open={Boolean(rejectTarget)}
        onOpenChange={(o) => !o && setRejectTarget(null)}
        title="Từ chối tin tuyển dụng"
        confirmLabel="Xác nhận từ chối"
        loading={moderateMutation.isPending}
        onSubmit={(reason) => {
          if (rejectTarget) {
            moderateMutation.mutate({ id: rejectTarget.id, decision: 'REJECT', reason });
          }
        }}
      />
    </div>
  );
}
