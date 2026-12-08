import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FileText, Lock } from 'lucide-react';
import { defensesApi } from '../../features/defenses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { OfficialDefenseMinutesModal } from '../../components/print/OfficialDefenseMinutesModal';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

export function CouncilMinutesPage() {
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
  const [conclusion, setConclusion] = useState<'PASS' | 'FAIL' | 'NEEDS_REVISION' | 'POSTPONED'>('PASS');
  const [notes, setNotes] = useState('');
  const [confirmClose, setConfirmClose] = useState(false);
  const [minutesModalOpen, setMinutesModalOpen] = useState(false);

  const activeSchedule = schedules.find((s) => s.id === selectedId) ?? schedules[0] ?? null;

  useEffect(() => {
    if (activeSchedule?.minutes) {
      const c = activeSchedule.minutes.conclusion;
      if (c === 'PASS' || c === 'FAIL' || c === 'NEEDS_REVISION' || c === 'POSTPONED') {
        setConclusion(c);
      }
      setNotes(activeSchedule.minutes.notes ?? '');
    } else {
      setConclusion('PASS');
      setNotes('');
    }
  }, [activeSchedule]);

  const saveMutation = useMutation({
    mutationFn: () =>
      defensesApi.saveMinutes(activeSchedule!.id, {
        conclusion,
        notes: notes.trim(),
      }),
    onSuccess: () => {
      toast({ title: 'Đã lưu biên bản bảo vệ', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['defense-schedules'] });
    },
    onError: (err) => {
      toast({ title: extractApiErrorMessage(err), variant: 'error' });
    },
  });

  const closeMutation = useMutation({
    mutationFn: () => defensesApi.closeSession(activeSchedule!.id),
    onSuccess: () => {
      toast({
        title: 'Đã chốt phiên bảo vệ & tính điểm Hội đồng',
        variant: 'success',
      });
      setConfirmClose(false);
      void queryClient.invalidateQueries({ queryKey: ['defense-schedules'] });
      void queryClient.invalidateQueries({ queryKey: ['grades'] });
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || 'Chưa đủ số thành viên bắt buộc hoặc chưa có biên bản.';
      toast({ title: 'Không thể chốt phiên', description: msg, variant: 'error' });
      setConfirmClose(false);
    },
  });

  if (!activeSchedule) {
    return <PageHeader title="Biên bản bảo vệ Hội đồng" />;
  }

  const panel = panels.find((p) => p.id === activeSchedule.panel_id);
  const requiredCount = panel?.members.filter((m) => m.required_flag).length ?? 3;
  const confirmedCount = activeSchedule.scores.filter((s) => s.status === 'CONFIRMED').length;
  const hasQuorum =
    confirmedCount >= requiredCount || activeSchedule.minutes?.conclusion === 'POSTPONED';

  return (
    <div className="space-y-6">
      <PageHeader
        title="Biên bản & Chốt phiên bảo vệ"
        description="Thư ký / Chủ tịch lập biên bản kết luận và chỉ được chốt phiên khi đủ số thành viên bắt buộc đã nộp điểm (Quorum)."
        actions={
          <Select
            value={activeSchedule.id}
            onChange={(e) => setSelectedId(e.target.value)}
            className="w-72"
            aria-label="Chọn phiên bảo vệ"
          >
            {schedules.map((s) => (
              <option key={s.id} value={s.id}>
                {s.student_name} ({s.student_code})
              </option>
            ))}
          </Select>
        }
      />

      <Card>
        <CardHeader>
          <div>
            <h2 className="text-base font-semibold">
              Biên bản bảo vệ: {activeSchedule.student_name} ({activeSchedule.student_code})
            </h2>
            <p className="text-xs text-slate-500">
              {activeSchedule.topic_title} · Quorum đã xác nhận: {confirmedCount}/{requiredCount} thành viên bắt buộc
            </p>
          </div>
          <StatusBadge status={activeSchedule.status} />
        </CardHeader>
        <CardContent className="space-y-4">
          <FormField label="Kết luận của Hội đồng">
            <Select
              value={conclusion}
              onChange={(e) => setConclusion(e.target.value as typeof conclusion)}
            >
              <option value="PASS">Thông qua (PASS)</option>
              <option value="NEEDS_REVISION">Thông qua có điều kiện chỉnh sửa quyển</option>
              <option value="FAIL">Không đạt (FAIL)</option>
              <option value="POSTPONED">Hoãn bảo vệ (POSTPONED)</option>
            </Select>
          </FormField>

          <FormField label="Nội dung biên bản hỏi đáp & kiến nghị chỉnh sửa" required>
            <Textarea
              rows={5}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Ghi tóm tắt nội dung trình bày, câu hỏi của từng thành viên và yêu cầu chỉnh sửa sau bảo vệ..."
            />
          </FormField>

          <div className="flex flex-wrap justify-end gap-2.5">
            <Button variant="outline" onClick={() => setMinutesModalOpen(true)}>
              <FileText className="h-4 w-4" />
              Xem &amp; In Biên bản Mẫu 17
            </Button>
            <Button
              variant="outline"
              disabled={notes.trim().length < 5}
              loading={saveMutation.isPending}
              onClick={() => saveMutation.mutate()}
            >
              <CheckCircle2 className="h-4 w-4" />
              Lưu biên bản
            </Button>
            <Button
              disabled={!hasQuorum || !activeSchedule.minutes || activeSchedule.status === 'COMPLETED'}
              onClick={() => setConfirmClose(true)}
            >
              <Lock className="h-4 w-4" />
              Chốt phiên bảo vệ (Quorum {confirmedCount}/{requiredCount})
            </Button>
          </div>
        </CardContent>
      </Card>

      <OfficialDefenseMinutesModal
        scheduleId={activeSchedule.id}
        open={minutesModalOpen}
        onOpenChange={setMinutesModalOpen}
      />

      <ConfirmDialog
        open={confirmClose}
        onOpenChange={setConfirmClose}
        title="Chốt phiên bảo vệ & tổng hợp điểm Hội đồng?"
        description="Sau khi chốt phiên, điểm trung bình Hội đồng sẽ được khóa để đưa vào bảng điểm ĐATN."
        confirmLabel="Chốt phiên"
        loading={closeMutation.isPending}
        onConfirm={() => closeMutation.mutate()}
      />
    </div>
  );
}
