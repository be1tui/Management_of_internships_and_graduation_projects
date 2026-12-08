import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, EyeOff } from 'lucide-react';
import { defensesApi } from '../../features/defenses/api';
import { useAuth } from '../../features/auth/auth-context';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { RubricCriterionItem } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { DEFAULT_COUNCIL_RUBRIC, RubricForm } from '../../components/forms/RubricForm';
import { PrintableEvaluationSheet } from '../../components/print/PrintableEvaluationSheet';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

export function CouncilScoringPage() {
  const { me } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data: schedules = [] } = useQuery({
    queryKey: ['defense-schedules', 'council'],
    queryFn: () => defensesApi.listSchedules('council'),
  });
  const { data: panels = [] } = useQuery({
    queryKey: ['defense-panels'],
    queryFn: () => defensesApi.listPanels(),
  });

  const [selectedId, setSelectedId] = useState('');
  const [rubric, setRubric] = useState<RubricCriterionItem[]>(DEFAULT_COUNCIL_RUBRIC);
  const [notes, setNotes] = useState('');

  const activeSchedule =
    schedules.find((s) => s.id === selectedId) ?? schedules[0] ?? null;

  useEffect(() => {
    if (activeSchedule && me) {
      const mine = activeSchedule.scores.find(
        (sc) => (sc.staff_id ?? sc.member_id) === me.user.id,
      );
      if (mine) {
        setRubric(
          mine.rubric_items && mine.rubric_items.length > 0
            ? mine.rubric_items
            : DEFAULT_COUNCIL_RUBRIC,
        );
        setNotes(mine.notes ?? '');
      } else {
        setRubric(DEFAULT_COUNCIL_RUBRIC);
        setNotes('');
      }
    }
  }, [activeSchedule, me]);

  const submitMutation = useMutation({
    mutationFn: () =>
      defensesApi.submitCouncilScore(activeSchedule!.id, {
        rubric_items: rubric,
        notes: notes.trim(),
        confirm: true,
      }),
    onSuccess: () => {
      toast({
        title: 'Đã nộp phiếu chấm Hội đồng độc lập',
        variant: 'success',
      });
      void queryClient.invalidateQueries({ queryKey: ['defense-schedules'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  if (!activeSchedule) {
    return (
      <div className="space-y-6">
        <PageHeader title="Chấm điểm Hội đồng bảo vệ" />
        <p className="text-sm text-slate-500">Chưa có phiên bảo vệ được phân công.</p>
      </div>
    );
  }

  const panel = panels.find((p) => p.id === activeSchedule.panel_id);
  const requiredCount = panel?.members.filter((m) => m.required_flag).length ?? 3;
  const myScore = activeSchedule.scores.find(
    (sc) => (sc.staff_id ?? sc.member_id) === me?.user.id,
  );
  const isScoreLocked = myScore?.status === 'CONFIRMED' || activeSchedule.status === 'COMPLETED';
  const canSeePeerScores = Boolean(myScore) || activeSchedule.scores.length >= requiredCount;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Chấm điểm Hội đồng bảo vệ (Phiếu A2.2 — Rubric 4)"
        description="Quy tắc chấm độc lập (Blind Scoring): 5 tiêu chí × 2,0đ (CLO3.2, CLO3.3, CLO4.6–CLO4.8). Điểm thành viên khác chỉ hiển thị sau khi bạn nộp phiếu."
        actions={
          <Select
            value={activeSchedule.id}
            onChange={(e) => setSelectedId(e.target.value)}
            className="w-72"
            aria-label="Chọn phiên bảo vệ"
          >
            {schedules.map((s) => (
              <option key={s.id} value={s.id}>
                {s.student_name} ({s.student_code}) · {s.room}
              </option>
            ))}
          </Select>
        }
      />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <Card className="xl:col-span-2">
          <CardHeader>
            <div>
              <h2 className="text-base font-semibold">
                {activeSchedule.student_name} ({activeSchedule.student_code})
              </h2>
              <p className="text-xs text-slate-500">{activeSchedule.topic_title}</p>
            </div>
            <StatusBadge status={activeSchedule.status} />
          </CardHeader>
          <CardContent className="space-y-4">
            <RubricForm
              items={rubric}
              onChange={setRubric}
              readOnly={isScoreLocked}
              showLevelGuide
              title="Phiếu A2.2 — Rubric 4 Hội đồng bảo vệ (5 × 2,0đ = 10,0đ)"
            />
            <FormField label="Nhận xét & Câu hỏi phản biện tại Hội đồng" required>
              <Textarea
                rows={4}
                disabled={isScoreLocked}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Ghi nhận câu trả lời phản biện, ưu điểm và điểm cần hoàn thiện..."
              />
            </FormField>
            <div className="flex flex-wrap justify-end gap-2">
              <PrintableEvaluationSheet
                sheetCode="A2.2"
                studentName={activeSchedule.student_name}
                studentCode={activeSchedule.student_code}
                topicOrUnit={activeSchedule.topic_title}
                evaluatorName={me?.user.full_name}
                items={rubric}
                comments={notes}
              />
              <Button
                disabled={isScoreLocked || notes.trim().length < 5}
                loading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {isScoreLocked
                  ? 'Phiếu đã xác nhận (CONFIRMED)'
                  : myScore
                    ? 'Cập nhật phiếu chấm của tôi'
                    : 'Nộp phiếu chấm độc lập'}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="xl:col-span-1">
          <CardHeader>
            <h2 className="text-sm font-semibold">
              Tổng hợp phiếu chấm ({activeSchedule.scores.length}/{requiredCount})
            </h2>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {!canSeePeerScores ? (
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 p-4 text-center space-y-2">
                <EyeOff className="h-5 w-5 mx-auto text-slate-400" />
                <p className="font-medium text-slate-700 dark:text-slate-200">
                  Điểm các thành viên khác đang được ẩn
                </p>
                <p className="text-slate-500">
                  Để đảm bảo chấm độc lập (blind scoring), vui lòng nộp phiếu chấm của bạn trước khi xem điểm của hội đồng.
                </p>
              </div>
            ) : (
              activeSchedule.scores.map((sc) => (
                <div
                  key={sc.id}
                  className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 p-3"
                >
                  <div>
                    <p className="font-semibold">{sc.member_name}</p>
                    <p className="text-slate-500">{sc.member_role}</p>
                  </div>
                  <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400 tabular-nums">
                    {formatScore(sc.final_score, 2)}
                  </span>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
