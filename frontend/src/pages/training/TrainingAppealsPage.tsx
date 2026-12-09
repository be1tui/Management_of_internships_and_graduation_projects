import React, { useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, CheckCircle2, X } from 'lucide-react';
import { gradesApi } from '../../features/grades/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateTimeVN, formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { GradeAppeal, GradeChangeRequest } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { OfferingFilterBar, useOfferingFilter } from '../../components/common/OfferingFilterBar';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input } from '../../components/ui/input';

export function TrainingAppealsPage() {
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
  const [appealTarget, setAppealTarget] = useState<{
    appeal: GradeAppeal;
    status: 'ACCEPTED' | 'REJECTED';
  } | null>(null);
  const [applyTarget, setApplyTarget] = useState<GradeChangeRequest | null>(null);
  const [newTtScore, setNewTtScore] = useState('');
  const [newAdvisorScore, setNewAdvisorScore] = useState('');
  const [newReviewerScore, setNewReviewerScore] = useState('');
  const [newCouncilScore, setNewCouncilScore] = useState('');

  const { data: appeals = [] } = useQuery({
    queryKey: ['grade-appeals', offeringId, includeArchived],
    queryFn: () =>
      gradesApi.listAppeals({
        offering_id: offeringId || undefined,
        include_archived: includeArchived || undefined,
      }),
  });

  const { data: changeRequests = [] } = useQuery({
    queryKey: ['grade-change-requests', offeringId, includeArchived],
    queryFn: () =>
      gradesApi.listChangeRequests({
        offering_id: offeringId || undefined,
        include_archived: includeArchived || undefined,
      }),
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
      void queryClient.invalidateQueries({ queryKey: ['grade-change-requests'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const applyMutation = useMutation({
    mutationFn: (id: string) => {
      const payload: {
        tt_score?: number;
        advisor_score?: number;
        reviewer_score?: number;
        council_score?: number;
      } = {};
      if (newTtScore.trim() !== '') payload.tt_score = Number(newTtScore);
      if (newAdvisorScore.trim() !== '') payload.advisor_score = Number(newAdvisorScore);
      if (newReviewerScore.trim() !== '') payload.reviewer_score = Number(newReviewerScore);
      if (newCouncilScore.trim() !== '') payload.council_score = Number(newCouncilScore);
      return gradesApi.applyChangeRequest(id, payload);
    },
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
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const openApplyDialog = (req: GradeChangeRequest) => {
    const base = req.proposed_scores ?? req.old_scores;
    setApplyTarget(req);
    setNewTtScore(base?.tt_score != null ? String(base.tt_score) : '');
    setNewAdvisorScore(base?.advisor_score != null ? String(base.advisor_score) : '');
    setNewReviewerScore(base?.reviewer_score != null ? String(base.reviewer_score) : '');
    setNewCouncilScore(base?.council_score != null ? String(base.council_score) : '');
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Phúc khảo & Yêu cầu đính chính điểm sau khóa"
        description="Bảng điểm LOCKED/PUBLISHED không sửa trực tiếp; phê duyệt đính chính sẽ sinh phiên bản bảng điểm mới và giữ nguyên dấu vết phiên bản cũ."
      />

      <OfferingFilterBar
        offeringId={offeringId}
        onOfferingChange={setOfferingId}
        includeArchived={includeArchived}
        onIncludeArchivedChange={setIncludeArchived}
        offerings={offerings}
        isReadOnly={isReadOnly}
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
                      disabled={isReadOnly}
                      onClick={() => setAppealTarget({ appeal: a, status: 'ACCEPTED' })}
                    >
                      Chấp thuận rà soát
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={isReadOnly}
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
            {changeRequests.map((req) => {
              const oldScores = req.old_scores ?? {
                tt_score: null,
                advisor_score: null,
                reviewer_score: null,
                council_score: null,
                final_display_score: null,
              };
              const proposedScores = req.proposed_scores ?? oldScores;
              return (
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
                        TT: {formatScore(oldScores.tt_score)} · GVHD:{' '}
                        {formatScore(oldScores.advisor_score)}
                        {oldScores.reviewer_score != null
                          ? ` · GVPB: ${formatScore(oldScores.reviewer_score)}`
                          : ''}{' '}
                        · HĐ: {formatScore(oldScores.council_score)}
                      </p>
                      <p className="font-bold">
                        Tổng kết: {formatScore(oldScores.final_display_score)}
                      </p>
                    </div>
                    <div className="sm:col-span-1 flex justify-center">
                      <ArrowRight className="h-4 w-4 text-indigo-500" />
                    </div>
                    <div className="sm:col-span-5 space-y-0.5">
                      <p className="font-semibold text-indigo-600 dark:text-indigo-400">
                        {req.status === 'APPLIED' ? 'Phiên bản mới đã áp dụng' : 'Điểm cơ sở hiện hành'}
                      </p>
                      <p>
                        TT: {formatScore(proposedScores.tt_score)} · GVHD:{' '}
                        {formatScore(proposedScores.advisor_score)}
                        {proposedScores.reviewer_score != null
                          ? ` · GVPB: ${formatScore(proposedScores.reviewer_score)}`
                          : ''}{' '}
                        · HĐ: {formatScore(proposedScores.council_score)}
                      </p>
                      <p className="font-bold text-indigo-600 dark:text-indigo-400">
                        Tổng kết: {formatScore(proposedScores.final_display_score)}
                      </p>
                    </div>
                  </div>

                  {(req.status === 'APPROVED' || req.status === 'PENDING') && (
                    <Button size="sm" disabled={isReadOnly} onClick={() => openApplyDialog(req)}>
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Nhập điểm mới & Sinh phiên bản v+1
                    </Button>
                  )}
                </div>
              );
            })}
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

      <Dialog.Root open={Boolean(applyTarget)} onOpenChange={(o) => !o && setApplyTarget(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <Dialog.Title className="text-base font-semibold">
                  Áp dụng đính chính & Tạo phiên bản điểm mới
                </Dialog.Title>
                <p className="text-xs text-slate-500 mt-1">
                  {applyTarget?.student_name} ({applyTarget?.student_code})
                </p>
              </div>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Điểm Thực tập (TT)">
                <Input
                  type="number"
                  step="0.01"
                  min={0}
                  max={10}
                  value={newTtScore}
                  onChange={(e) => setNewTtScore(e.target.value)}
                />
              </FormField>
              <FormField label="Điểm GVHD">
                <Input
                  type="number"
                  step="0.01"
                  min={0}
                  max={10}
                  value={newAdvisorScore}
                  onChange={(e) => setNewAdvisorScore(e.target.value)}
                />
              </FormField>
              {applyTarget?.old_scores?.reviewer_score != null && (
                <FormField label="Điểm GVPB">
                  <Input
                    type="number"
                    step="0.01"
                    min={0}
                    max={10}
                    value={newReviewerScore}
                    onChange={(e) => setNewReviewerScore(e.target.value)}
                  />
                </FormField>
              )}
              <FormField label="Điểm Hội đồng">
                <Input
                  type="number"
                  step="0.01"
                  min={0}
                  max={10}
                  value={newCouncilScore}
                  onChange={(e) => setNewCouncilScore(e.target.value)}
                />
              </FormField>
            </div>
            <p className="text-xs text-slate-500">
              Hệ thống tự tính lại điểm tổng kết theo policy snapshot gốc và tạo phiên bản mới (PUBLISHED), bảo toàn nguyên bản cũ.
            </p>
            <div className="flex justify-end gap-2 pt-1">
              <Dialog.Close asChild>
                <Button variant="outline">Hủy</Button>
              </Dialog.Close>
              <Button
                loading={applyMutation.isPending}
                onClick={() => applyTarget && applyMutation.mutate(applyTarget.id)}
              >
                Áp dụng phiên bản mới
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
