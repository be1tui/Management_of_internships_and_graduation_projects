import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { thesesApi } from '../../features/theses/api';
import { AssignmentReportButton } from '../../features/similarity/AssignmentReportButton';
import { useToast } from '../../hooks/use-toast';
import type { ThesisAssignment } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';

export function AdvisorStudentsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [target, setTarget] = useState<{
    assignment: ThesisAssignment;
    eligibility: 'READY' | 'NOT_READY';
  } | null>(null);

  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'advisor'],
    queryFn: () => thesesApi.listAssignments('advisor'),
  });

  const eligibilityMutation = useMutation({
    mutationFn: ({
      id,
      eligibility,
      reason,
    }: {
      id: string;
      eligibility: 'READY' | 'NOT_READY';
      reason: string;
    }) => thesesApi.setDefenseEligibility(id, { defense_eligibility: eligibility, reason }),
    onSuccess: () => {
      toast({ title: 'Đã cập nhật điều kiện bảo vệ', variant: 'success' });
      setTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['thesis-assignments'] });
    },
  });

  const columns: DataColumn<ThesisAssignment>[] = [
    {
      key: 'student_name',
      header: 'Sinh viên',
      sortable: true,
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
      key: 'topic_title',
      header: 'Đề tài ĐATN',
      render: (r) => <span className="text-xs font-medium">{r.topic_title}</span>,
    },
    {
      key: 'defense_eligibility',
      header: 'Điều kiện bảo vệ',
      render: (r) => <StatusBadge status={r.defense_eligibility} />,
    },
    {
      key: 'actions',
      header: 'Xác nhận điều kiện',
      align: 'right',
      render: (r) => (
        <div className="flex flex-wrap justify-end gap-2">
          <AssignmentReportButton assignmentId={r.id} title={r.student_name} />
          <Button
            size="sm"
            variant="outline"
            onClick={() => setTarget({ assignment: r, eligibility: 'READY' })}
          >
            Đủ ĐK bảo vệ
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={() => setTarget({ assignment: r, eligibility: 'NOT_READY' })}
          >
            Chưa đủ ĐK
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Sinh viên hướng dẫn & Điều kiện bảo vệ"
        description="GVHD xác nhận điều kiện bảo vệ (READY / NOT_READY) kèm lý do cụ thể trước khi Khoa xếp lịch Hội đồng."
      />

      <DataTable
        data={assignments}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên hoặc tên đề tài..."
      />

      <ApprovalModal
        open={Boolean(target)}
        onOpenChange={(o) => !o && setTarget(null)}
        title={
          target?.eligibility === 'READY'
            ? 'Xác nhận đủ điều kiện bảo vệ'
            : 'Đánh dấu chưa đủ điều kiện bảo vệ'
        }
        description={`Sinh viên: ${target?.assignment.student_name} (${target?.assignment.student_code})`}
        variant={target?.eligibility === 'READY' ? 'primary' : 'danger'}
        confirmLabel="Xác nhận"
        reasonLabel="Nhận xét căn cứ xác nhận điều kiện"
        loading={eligibilityMutation.isPending}
        onSubmit={(reason) => {
          if (target) {
            eligibilityMutation.mutate({
              id: target.assignment.id,
              eligibility: target.eligibility,
              reason,
            });
          }
        }}
      />
    </div>
  );
}
