import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { ReviewerAssignment, ReviewerConclusion, RubricCriterionItem } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { DEFAULT_REVIEWER_RUBRIC, RubricForm } from '../../components/forms/RubricForm';
import { PrintableEvaluationSheet } from '../../components/print/PrintableEvaluationSheet';
import { EmptyState } from '../../components/common/EmptyState';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

export function ReviewerAssignmentsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ReviewerAssignment | null>(null);
  const [conclusion, setConclusion] = useState<ReviewerConclusion>('ACCEPT');
  const [comments, setComments] = useState('');
  const [rubric, setRubric] = useState<RubricCriterionItem[]>(DEFAULT_REVIEWER_RUBRIC);

  const { data: assignments = [] } = useQuery({
    queryKey: ['reviewer-assignments', 'me'],
    queryFn: () => thesesApi.listReviewerAssignments('me'),
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      thesesApi.submitReviewerEvaluation(selected!.id, {
        conclusion,
        comments: comments.trim(),
        rubric_items: rubric,
      }),
    onSuccess: () => {
      toast({ title: 'Đã nộp kết quả phản biện độc lập', variant: 'success' });
      setSelected(null);
      void queryClient.invalidateQueries({ queryKey: ['reviewer-assignments'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const isReviewLocked =
    selected?.status === 'COMPLETED' || Boolean(selected?.evaluation);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ Phản biện độc lập (Phiếu A2.1 — Rubric 3)"
        description="Giảng viên phản biện độc lập (khác GVHD) chấm 5 tiêu chí × 2,0đ (CLO3.3, CLO4.3–CLO4.6) kèm gợi ý mức A/B/C/D/F và đề xuất điều kiện bảo vệ."
      />

      {assignments.length === 0 ? (
        <EmptyState title="Chưa có hồ sơ được phân công phản biện" />
      ) : (
        <div className="space-y-3">
          {assignments.map((r) => (
            <Card key={r.id}>
              <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold">
                      {r.student_name} ({r.student_code})
                    </h3>
                    <StatusBadge status={r.status} />
                    {r.evaluation && <StatusBadge status={r.evaluation.conclusion} />}
                  </div>
                  <p className="text-sm text-slate-700 dark:text-slate-200">{r.topic_title}</p>
                  <p className="text-xs text-slate-500">
                    GVHD: {r.advisor_name}
                    {r.evaluation?.score != null ? ` · Điểm A2.1: ${formatScore(r.evaluation.score)} / 10` : ''}
                  </p>
                </div>
                <Button
                  size="sm"
                  onClick={() => {
                    setSelected(r);
                    setConclusion(r.evaluation?.conclusion ?? 'ACCEPT');
                    setComments(r.evaluation?.comments ?? '');
                    setRubric(
                      r.evaluation?.rubric_items && r.evaluation.rubric_items.length > 0
                        ? r.evaluation.rubric_items
                        : DEFAULT_REVIEWER_RUBRIC,
                    );
                  }}
                >
                  {r.evaluation ? 'Xem phiếu phản biện' : 'Chấm phản biện'}
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Phản biện: ${selected?.student_name ?? ''}`}
        subtitle={selected?.topic_title}
        widthClass="max-w-2xl"
        footer={
          selected && (
            <>
              <PrintableEvaluationSheet
                sheetCode="A2.1"
                studentName={selected.student_name}
                studentCode={selected.student_code}
                topicOrUnit={selected.topic_title}
                evaluatorName={selected.reviewer_name}
                items={rubric}
                comments={comments}
                conclusionLabel={conclusion}
              />
              <Button variant="outline" onClick={() => setSelected(null)}>
                Đóng
              </Button>
              <Button
                disabled={isReviewLocked || comments.trim().length < 5}
                loading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {isReviewLocked ? 'Đã nộp phiếu phản biện' : 'Nộp phiếu phản biện'}
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-4">
            <RubricForm
              items={rubric}
              onChange={setRubric}
              readOnly={isReviewLocked}
              showLevelGuide
              title="Phiếu A2.1 — Rubric 3 Phản biện độc lập (5 × 2,0đ = 10,0đ)"
            />
            <FormField label="Kết luận phản biện">
              <Select
                disabled={isReviewLocked}
                value={conclusion}
                onChange={(e) => setConclusion(e.target.value as ReviewerConclusion)}
              >
                <option value="ACCEPT">Đồng ý cho bảo vệ (ACCEPT)</option>
                <option value="REVISION_REQUIRED">Cần chỉnh sửa quyển trước bảo vệ</option>
                <option value="NOT_READY">Chưa đạt yêu cầu bảo vệ (NOT_READY)</option>
              </Select>
            </FormField>
            <FormField label="Nhận xét chi tiết & Câu hỏi phản biện" required>
              <Textarea
                rows={4}
                disabled={isReviewLocked}
                value={comments}
                onChange={(e) => setComments(e.target.value)}
                placeholder="Ghi rõ điểm mạnh, hạn chế và câu hỏi đặt cho sinh viên tại buổi bảo vệ..."
              />
            </FormField>
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
