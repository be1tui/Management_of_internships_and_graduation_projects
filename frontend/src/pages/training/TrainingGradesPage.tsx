import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Calculator, CheckCircle2, Lock, Send } from 'lucide-react';
import { gradesApi } from '../../features/grades/api';
import { canTransitionGradeStatus } from '../../lib/business-rules';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { FinalGrade } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { OfferingFilterBar, useOfferingFilter } from '../../components/common/OfferingFilterBar';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';

export function TrainingGradesPage() {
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
  const [confirmAction, setConfirmAction] = useState<{
    grade: FinalGrade;
    action: 'approve' | 'lock' | 'publish';
    title: string;
    description: string;
  } | null>(null);

  const { data: grades = [] } = useQuery({
    queryKey: ['grades', 'all', offeringId, includeArchived],
    queryFn: () =>
      gradesApi.listGrades({
        offering_id: offeringId || undefined,
        include_archived: includeArchived || undefined,
      }),
  });

  const recalcMutation = useMutation({
    mutationFn: () => gradesApi.recalculateAll(offeringId || undefined),
    onSuccess: () => {
      toast({ title: 'Đã tính lại toàn bộ bảng điểm đủ thành phần', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['grades'] });
    },
  });

  const transitionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'approve' | 'lock' | 'publish' }) =>
      gradesApi.transitionGrade(id, action),
    onSuccess: () => {
      toast({ title: 'Đã cập nhật trạng thái bảng điểm', variant: 'success' });
      setConfirmAction(null);
      void queryClient.invalidateQueries({ queryKey: ['grades'] });
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || 'Chuyển trạng thái không hợp lệ.';
      toast({ title: 'Lỗi chuyển trạng thái', description: msg, variant: 'error' });
    },
  });

  const columns: DataColumn<FinalGrade>[] = [
    {
      key: 'student_name',
      header: 'Sinh viên',
      sortable: true,
      render: (r) => (
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.student_name}</p>
          <p className="text-xs text-slate-500">
            {r.student_code} · {r.class_code} · v{r.version}
          </p>
        </div>
      ),
    },
    {
      key: 'tt_score',
      header: 'TT (A1.1)',
      align: 'right',
      render: (r) => <span className="text-xs tabular-nums">{formatScore(r.tt_score)}</span>,
    },
    {
      key: 'advisor_score',
      header: 'GVHD (A1.2)',
      align: 'right',
      render: (r) => <span className="text-xs tabular-nums">{formatScore(r.advisor_score)}</span>,
    },
    {
      key: 'reviewer_score',
      header: 'GVPB (A2.1)',
      align: 'right',
      render: (r) => <span className="text-xs tabular-nums">{formatScore(r.reviewer_score ?? null)}</span>,
    },
    {
      key: 'council_score',
      header: 'HĐ (A2.2)',
      align: 'right',
      render: (r) => <span className="text-xs tabular-nums">{formatScore(r.council_score)}</span>,
    },
    {
      key: 'final_display_score',
      header: 'Tổng kết',
      align: 'right',
      render: (r) => (
        <div className="text-right">
          <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400 tabular-nums">
            {formatScore(r.final_display_score)}
          </span>
          {r.letter_grade && (
            <p className="text-[11px] text-slate-500 tabular-nums">
              {r.letter_grade} · {r.gpa_4?.toFixed(1) ?? '—'}
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'grade_status',
      header: 'Trạng thái',
      render: (r) => <StatusBadge status={r.grade_status} />,
    },
    {
      key: 'actions',
      header: 'Quy trình duyệt & khóa',
      align: 'right',
      render: (r) => (
        <div className="flex justify-end gap-1.5">
          {canTransitionGradeStatus(r.grade_status, 'APPROVED') && (
            <Button
              size="sm"
              variant="outline"
              disabled={isReadOnly}
              onClick={() =>
                setConfirmAction({
                  grade: r,
                  action: 'approve',
                  title: 'Phê duyệt bảng điểm?',
                  description: `Phê duyệt điểm tổng kết ${formatScore(r.final_display_score)} cho ${r.student_name}.`,
                })
              }
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Phê duyệt
            </Button>
          )}
          {canTransitionGradeStatus(r.grade_status, 'LOCKED') && (
            <Button
              size="sm"
              variant="outline"
              disabled={isReadOnly}
              onClick={() =>
                setConfirmAction({
                  grade: r,
                  action: 'lock',
                  title: 'Khóa bảng điểm (LOCKED)?',
                  description:
                    'Sau khi khóa, bảng điểm trở nên bất biến. Mọi chỉnh sửa về sau phải đi qua quy trình đính chính/phúc khảo tạo phiên bản mới.',
                })
              }
            >
              <Lock className="h-3.5 w-3.5" />
              Khóa điểm
            </Button>
          )}
          {canTransitionGradeStatus(r.grade_status, 'PUBLISHED') && (
            <Button
              size="sm"
              disabled={isReadOnly}
              onClick={() =>
                setConfirmAction({
                  grade: r,
                  action: 'publish',
                  title: 'Công bố bảng điểm cho sinh viên?',
                  description: `Điểm của ${r.student_name} sẽ hiển thị chính thức và mở quyền gửi phúc khảo trong thời hạn quy định.`,
                })
              }
            >
              <Send className="h-3.5 w-3.5" />
              Công bố
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bảng điểm tổng hợp, Khóa & Công bố"
        description="Quy trình nghiêm ngặt: INCOMPLETE → CALCULATED → APPROVED → LOCKED → PUBLISHED. Điểm thiếu thành phần không bao giờ bị thay bằng 0."
        actions={
          <Button
            disabled={isReadOnly}
            loading={recalcMutation.isPending}
            onClick={() => recalcMutation.mutate()}
          >
            <Calculator className="h-4 w-4" />
            Tính lại điểm tự động
          </Button>
        }
      />

      <OfferingFilterBar
        offeringId={offeringId}
        onOfferingChange={setOfferingId}
        includeArchived={includeArchived}
        onIncludeArchivedChange={setIncludeArchived}
        offerings={offerings}
        isReadOnly={isReadOnly}
      />

      <DataTable
        data={grades}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên, MSSV, lớp..."
        exportFileName="bang-diem-tich-hop-12tc.csv"
      />

      <ConfirmDialog
        open={Boolean(confirmAction)}
        onOpenChange={(o) => !o && setConfirmAction(null)}
        title={confirmAction?.title ?? ''}
        description={confirmAction?.description ?? ''}
        confirmLabel="Xác nhận"
        loading={transitionMutation.isPending}
        onConfirm={() => {
          if (confirmAction) {
            transitionMutation.mutate({
              id: confirmAction.grade.id,
              action: confirmAction.action,
            });
          }
        }}
      />
    </div>
  );
}
