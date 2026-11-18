import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, CheckCircle2 } from 'lucide-react';
import { gradesApi } from '../../features/grades/api';
import { formatDateTimeVN, formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { GradeAppeal, GradeChangeRequest } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';

export function TrainingAppealsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [appealTarget, setAppealTarget] = useState<{
    appeal: GradeAppeal;
    status: 'ACCEPTED' | 'REJECTED';
  } | null>(null);
  const [applyTarget, setApplyTarget] = useState<GradeChangeRequest | null>(null);

  const { data: appeals = [] } = useQuery({
    queryKey: ['grade-appeals'],
    queryFn: () => gradesApi.listAppeals(),
  });

  const { data: changeRequests = [] } = useQuery({
    queryKey: ['grade-change-requests'],
    queryFn: () => gradesApi.listChangeRequests(),
  });

  const resolveMutation = useMutation({
    mutationFn: ({
      id,
      status,
      decision,
    }: {
      id: string;
      status: 'ACCEPTED' | 'REJECTED';
      decision: string;
    }) => gradesApi.resolveAppeal(id, { status, decision }),
    onSuccess: () => {
      toast({ title: 'Đã xử lý đơn phúc khảo', variant: 'success' });
      setAppealTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['grade-appeals'] });
    },
  });

  const applyMutation = useMutation({
    mutationFn: (id: string) => gradesApi.applyChangeRequest(id),
    onSuccess: (res) => {
      toast({
        title: `Đã tạo phiên bản bảng điểm mới #${res.new_grade.version}`,
        description: 'Bản ghi cũ được đánh dấu không còn hiện hành và bảo toàn lịch sử.',
        variant: 'success',
      });
      setApplyTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['grade-change-requests'] });
      void queryClient.invalidateQueries({ queryKey: ['grades'] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Phúc khảo & Yêu cầu đính chính điểm sau khóa"
        description="Bảng điểm LOCKED/PUBLISHED không sửa trực tiếp; phê duyệt đính chính sẽ sinh phiên bản bảng điểm mới và giữ nguyên dấu vết phiên bản cũ."
      />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Đơn phúc khảo từ sinh viên ({appeals.length})</h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {appeals.map((a) => (
              <div
                key={a.id}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm">
                    {a.student_name} ({a.student_code}) · {a.grade_type}
                  </span>
                  <StatusBadge status={a.status} />
                </div>
                <p className="text-slate-600 dark:text-slate-300">{a.reason}</p>
                <p className="text-slate-400 tabular-nums">
                  Gửi lúc: {formatDateTimeVN(a.requested_at)}
                </p>
                {['SUBMITTED', 'IN_REVIEW'].includes(a.status) && (
                  <div className="flex gap-2 pt-1">
                    <Button
                      size="sm"
                      onClick={() => setAppealTarget({ appeal: a, status: 'ACCEPTED' })}
                    >
                      Chấp thuận rà soát
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => setAppealTarget({ appeal: a, status: 'REJECTED' })}
                    >
                      Bác đơn
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">
              Yêu cầu đính chính điểm tạo phiên bản mới ({changeRequests.length})
            </h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {changeRequests.map((req) => (
              <div
                key={req.id}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm">
                    {req.student_name} ({req.student_code})
                  </span>
                  <StatusBadge
                    status={req.status === 'APPLIED' ? 'APPLIED_CHANGE' : req.status}
                  />
                </div>
                <p className="text-slate-600 dark:text-slate-300">{req.reason}</p>

                <div className="grid grid-cols-1 sm:grid-cols-11 items-center gap-2 rounded-lg bg-slate-50 dark:bg-slate-950/60 p-3 tabular-nums">
                  <div className="sm:col-span-5 space-y-0.5">
                    <p className="font-semibold text-slate-500">Điểm phiên bản cũ</p>
                    <p>
                      TT: {formatScore(req.old_scores.tt_score)} · GVHD:{' '}
                      {formatScore(req.old_scores.advisor_score)} · HĐ:{' '}
                      {formatScore(req.old_scores.council_score)}
                    </p>
                    <p className="font-bold">
                      Tổng kết: {formatScore(req.old_scores.final_display_score)}
                    </p>
                  </div>
                  <div className="sm:col-span-1 flex justify-center">
                    <ArrowRight className="h-4 w-4 text-indigo-500" />
                  </div>
                  <div className="sm:col-span-5 space-y-0.5">
                    <p className="font-semibold text-indigo-600 dark:text-indigo-400">
                      Đề xuất đính chính
                    </p>
                    <p>
                      TT: {formatScore(req.proposed_scores.tt_score)} · GVHD:{' '}
                      {formatScore(req.proposed_scores.advisor_score)} · HĐ:{' '}
                      {formatScore(req.proposed_scores.council_score)}
                    </p>
                    <p className="font-bold text-indigo-600 dark:text-indigo-400">
                      Tổng kết: {formatScore(req.proposed_scores.final_display_score)}
                    </p>
                  </div>
                </div>

                {req.status === 'PENDING' && (
                  <Button size="sm" onClick={() => setApplyTarget(req)}>
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Phê duyệt & Sinh phiên bản điểm mới
                  </Button>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <ApprovalModal
        open={Boolean(appealTarget)}
        onOpenChange={(o) => !o && setAppealTarget(null)}
        title={
          appealTarget?.status === 'ACCEPTED'
            ? 'Chấp thuận đơn phúc khảo'
            : 'Từ chối đơn phúc khảo'
        }
        variant={appealTarget?.status === 'ACCEPTED' ? 'primary' : 'danger'}
        confirmLabel="Lưu kết luận"
        loading={resolveMutation.isPending}
        onSubmit={(decision) => {
          if (appealTarget) {
            resolveMutation.mutate({
              id: appealTarget.appeal.id,
              status: appealTarget.status,
              decision,
            });
          }
        }}
      />

      <ConfirmDialog
        open={Boolean(applyTarget)}
        onOpenChange={(o) => !o && setApplyTarget(null)}
        title="Áp dụng đính chính & tạo phiên bản điểm mới?"
        description={`Hệ thống sẽ tạo phiên bản bảng điểm mới cho ${applyTarget?.student_name} với điểm tổng kết ${formatScore(applyTarget?.proposed_scores.final_display_score)} và lưu giữ nguyên bản ghi cũ.`}
        confirmLabel="Áp dụng phiên bản mới"
        loading={applyMutation.isPending}
        onConfirm={() => {
          if (applyTarget) applyMutation.mutate(applyTarget.id);
        }}
      />
    </div>
  );
}
