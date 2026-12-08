import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Eye } from 'lucide-react';
import { thesesApi, type AdvisorStudentRow } from '../../features/theses/api';
import { AssignmentReportButton } from '../../features/similarity/AssignmentReportButton';
import { formatGpa } from '../../lib/business-rules';
import { useToast } from '../../hooks/use-toast';
import type { ThesisAssignment } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';

export function AdvisorStudentsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [target, setTarget] = useState<{
    assignment: ThesisAssignment;
    eligibility: 'READY' | 'NOT_READY';
  } | null>(null);
  const [detailStudent, setDetailStudent] = useState<AdvisorStudentRow | null>(null);

  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'advisor'],
    queryFn: () => thesesApi.listAssignments('advisor'),
  });

  const { data: advisorStudents = [] } = useQuery({
    queryKey: ['thesis-advisor-students'],
    queryFn: () => thesesApi.listAdvisorStudents(),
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
        description="Danh sách sinh viên được Khoa phân công cho bạn và xác nhận điều kiện bảo vệ (READY / NOT_READY) trước khi Khoa xếp lịch Hội đồng."
      />

      {advisorStudents.length > 0 && (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Sinh viên được Khoa phân công ({advisorStudents.length})
            </h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {advisorStudents.map((s) => (
              <div
                key={s.enrollment_id}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {s.student_name}
                  </span>
                  {s.proposal_status ? (
                    <StatusBadge status={s.proposal_status} />
                  ) : (
                    <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-500">
                      Chưa đề xuất đề tài
                    </span>
                  )}
                </div>
                <p className="text-slate-500">
                  {s.student_code} {s.class_code ? `· ${s.class_code}` : ''} · {s.offering_name}
                </p>
                <p className="text-slate-700 dark:text-slate-300 truncate">
                  {s.topic_title ?? s.proposed_title ?? 'Sinh viên chưa gửi đề xuất đề tài'}
                </p>
                <p className="text-slate-500 tabular-nums">
                  GPA: {formatGpa(s.gpa)} {s.gpa_tier_label ? `(${s.gpa_tier_label})` : ''}
                </p>
                <div className="pt-1">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setDetailStudent(s)}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Xem chi tiết
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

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

      <EntityDrawer
        open={Boolean(detailStudent)}
        onOpenChange={(o) => !o && setDetailStudent(null)}
        title={`Chi tiết sinh viên: ${detailStudent?.student_name ?? ''}`}
        subtitle={detailStudent ? `${detailStudent.student_code} · ${detailStudent.offering_name}` : undefined}
      >
        {detailStudent && (
          <div className="space-y-4 text-sm">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
              <div className="flex justify-between gap-2">
                <span className="text-slate-500">Mã sinh viên:</span>
                <span className="font-medium">{detailStudent.student_code}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-slate-500">Lớp hành chính:</span>
                <span className="font-medium">{detailStudent.class_code || 'Chưa cập nhật'}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-slate-500">Email:</span>
                <span className="font-medium">{detailStudent.student_email || 'Chưa cập nhật'}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-slate-500">Đợt ĐATN:</span>
                <span className="font-medium">{detailStudent.offering_name}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-slate-500">GPA / Học lực:</span>
                <span className="font-medium tabular-nums">
                  {formatGpa(detailStudent.gpa)} {detailStudent.gpa_tier_label ? `(${detailStudent.gpa_tier_label})` : ''}
                </span>
              </div>
              {detailStudent.skills && (
                <div className="flex justify-between gap-2">
                  <span className="text-slate-500">Kỹ năng:</span>
                  <span className="font-medium text-right">{detailStudent.skills}</span>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Đề tài & Tiến độ
              </p>
              <p className="font-medium text-slate-900 dark:text-slate-100">
                {detailStudent.topic_title ?? detailStudent.proposed_title ?? 'Sinh viên chưa gửi đề xuất đề tài'}
              </p>
              <div className="flex flex-wrap items-center gap-2 pt-1">
                {detailStudent.proposal_status && <StatusBadge status={detailStudent.proposal_status} />}
                {detailStudent.defense_eligibility && <StatusBadge status={detailStudent.defense_eligibility} />}
              </div>
              {detailStudent.eligibility_reason && (
                <p className="text-xs text-slate-500 pt-1">
                  Lý do ĐK bảo vệ: {detailStudent.eligibility_reason}
                </p>
              )}
            </div>
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
