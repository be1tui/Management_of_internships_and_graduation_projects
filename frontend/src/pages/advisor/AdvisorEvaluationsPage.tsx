import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { RubricCriterionItem, ThesisAssignment } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { DEFAULT_ADVISOR_RUBRIC, RubricForm } from '../../components/forms/RubricForm';
import { PrintableEvaluationSheet } from '../../components/print/PrintableEvaluationSheet';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

export function AdvisorEvaluationsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ThesisAssignment | null>(null);
  const [rubric, setRubric] = useState<RubricCriterionItem[]>(DEFAULT_ADVISOR_RUBRIC);
  const [recommendation, setRecommendation] = useState<'READY' | 'NOT_READY' | 'NEEDS_REVISION'>('READY');
  const [comments, setComments] = useState('');

  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'advisor'],
    queryFn: () => thesesApi.listAssignments('advisor'),
  });

  const { data: evaluations = [] } = useQuery({
    queryKey: ['advisor-evaluations'],
    queryFn: () => thesesApi.listAdvisorEvaluations(),
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      thesesApi.submitAdvisorEvaluation(selected!.id, {
        rubric_items: rubric,
        defense_recommendation: recommendation,
        comments: comments.trim(),
      }),
    onSuccess: () => {
      toast({
        title: 'Đã lưu điểm hướng dẫn (40% ĐATN)',
        description: 'Điểm sẽ tự động đồng bộ vào bảng tính điểm tổng hợp.',
        variant: 'success',
      });
      setSelected(null);
      void queryClient.invalidateQueries({ queryKey: ['advisor-evaluations'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const selectedEvaluation = selected
    ? evaluations.find((e) => e.assignment_id === selected.id) ?? null
    : null;
  const isEvaluationLocked =
    selectedEvaluation?.status === 'SUBMITTED' || selectedEvaluation?.status === 'APPROVED';

  return (
    <div className="space-y-6">
      <PageHeader
        title="Chấm điểm Giảng viên hướng dẫn (Phiếu A1.2 — 8 tiêu chí CLO)"
        description="Đánh giá thường xuyên A1.2 theo mẫu chuẩn ĐH Vinh (CLO2.2–CLO4.4, tổng 10,0 điểm) và kiến nghị cho phép bảo vệ."
      />

      <div className="space-y-3">
        {assignments.map((a) => {
          const ev = evaluations.find((e) => e.assignment_id === a.id);
          return (
            <Card key={a.id}>
              <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold">
                      {a.student_name} ({a.student_code})
                    </h3>
                    {ev ? <StatusBadge status={ev.status} /> : <StatusBadge status="PENDING" customLabel="Chưa chấm" />}
                  </div>
                  <p className="text-xs text-slate-500">{a.topic_title}</p>
                  {ev && (
                    <p className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 tabular-nums">
                      Điểm GVHD hiện tại: {formatScore(ev.score)} / 10
                    </p>
                  )}
                </div>
                <Button
                  size="sm"
                  onClick={() => {
                    setSelected(a);
                    setRubric(
                      ev?.rubric_items && ev.rubric_items.length > 0
                        ? ev.rubric_items
                        : DEFAULT_ADVISOR_RUBRIC,
                    );
                    setRecommendation(ev?.defense_recommendation ?? 'READY');
                    setComments(ev?.comments ?? '');
                  }}
                >
                  {ev ? 'Xem / Cập nhật điểm' : 'Chấm điểm Rubric'}
                </Button>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Chấm điểm GVHD: ${selected?.student_name ?? ''}`}
        subtitle={selected?.topic_title}
        widthClass="max-w-2xl"
        footer={
          selected && (
            <>
              <PrintableEvaluationSheet
                sheetCode="A1.2"
                studentName={selected.student_name}
                studentCode={selected.student_code}
                topicOrUnit={selected.topic_title}
                evaluatorName={selected.advisor_name}
                items={rubric}
                comments={comments}
                conclusionLabel={recommendation}
              />
              <Button variant="outline" onClick={() => setSelected(null)}>
                Đóng
              </Button>
              <Button
                disabled={isEvaluationLocked || comments.trim().length < 5}
                loading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {isEvaluationLocked ? 'Đã nộp phiếu đánh giá' : 'Nộp điểm GVHD'}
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
              readOnly={isEvaluationLocked}
              title="Phiếu A1.2 — Tiêu chí đánh giá của GVHD (tổng 10,0đ)"
            />
            <FormField label="Kiến nghị bảo vệ trước Hội đồng">
              <Select
                disabled={isEvaluationLocked}
                value={recommendation}
                onChange={(e) => setRecommendation(e.target.value as typeof recommendation)}
              >
                <option value="READY">Đề nghị cho bảo vệ (READY)</option>
                <option value="NEEDS_REVISION">Cần hoàn thiện thêm trước bảo vệ</option>
                <option value="NOT_READY">Chưa đủ điều kiện bảo vệ (NOT_READY)</option>
              </Select>
            </FormField>
            <FormField label="Nhận xét tổng hợp của GVHD" required>
              <Textarea
                rows={4}
                disabled={isEvaluationLocked}
                value={comments}
                onChange={(e) => setComments(e.target.value)}
                placeholder="Nhận xét ưu điểm, hạn chế của đồ án..."
              />
            </FormField>
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
