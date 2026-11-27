import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { SimilarityButton } from '../../features/similarity/ReportPanel';
import { useToast } from '../../hooks/use-toast';
import type { ReviewerAssignment, ReviewerConclusion, RubricCriterionItem } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { DEFAULT_COUNCIL_RUBRIC, RubricForm } from '../../components/forms/RubricForm';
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
  const [rubric, setRubric] = useState<RubricCriterionItem[]>(DEFAULT_COUNCIL_RUBRIC);

  const { data: assignments = [] } = useQuery({
    queryKey: ['reviewer-assignments', 'me'],
    queryFn: () => thesesApi.listReviewerAssignments('me'),
  });

  const { data: reviewerStudents = [] } = useQuery({
    queryKey: ['thesis-reviewer-students'],
    queryFn: () => thesesApi.listReviewerStudents(),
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
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ Phản biện độc lập"
        description="Giảng viên phản biện độc lập (khác GVHD) đánh giá chất lượng quyển đồ án và đề xuất điều kiện bảo vệ."
      />

      {reviewerStudents.length > 0 && (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Sinh viên được Khoa phân công phản biện ({reviewerStudents.length})
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {reviewerStudents.map((s) => (
              <div
                key={s.enrollment_id}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {s.student_name}
                  </span>
                  {s.review_status ? (
                    <StatusBadge status={s.review_status} />
                  ) : s.submission_status ? (
                    <StatusBadge status={s.submission_status} />
                  ) : (
                    <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-500">
                      Chưa nộp quyển ĐATN
                    </span>
                  )}
                </div>
                <p className="text-slate-500">
                  {s.student_code} {s.class_code ? `· ${s.class_code}` : ''} · {s.offering_name}
                </p>
                <p className="text-slate-700 dark:text-slate-300 truncate">
                  {s.topic_title ?? 'Sinh viên chưa có đề tài chính thức'}
                </p>
                {s.advisor_name && <p className="text-slate-500">GVHD: {s.advisor_name}</p>}
              </div>
            ))}
          </div>
        </div>
      )}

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
                  <p className="text-xs text-slate-500">GVHD: {r.advisor_name}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                {['ASSIGNED', 'IN_REVIEW'].includes(r.status) && (
                  <SimilarityButton versionId={r.submission_version_id} title={r.student_name} action="REVIEWER_COMMENT" />
                )}
                <Button
                  size="sm"
                  onClick={() => {
                    setSelected(r);
                    setConclusion(r.evaluation?.conclusion ?? 'ACCEPT');
                    setComments(r.evaluation?.comments ?? '');
                    setRubric(r.evaluation?.rubric_items ?? DEFAULT_COUNCIL_RUBRIC);
                  }}
                >
                  {r.evaluation ? 'Xem / Sửa nhận xét' : 'Chấm phản biện'}
                </Button>
                </div>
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
              <Button variant="outline" onClick={() => setSelected(null)}>
                Đóng
              </Button>
              <Button
                disabled={comments.trim().length < 5}
                loading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                Nộp phiếu phản biện
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-4">
            <RubricForm items={rubric} onChange={setRubric} title="Rubric đánh giá phản biện" />
            <FormField label="Kết luận phản biện">
              <Select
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
