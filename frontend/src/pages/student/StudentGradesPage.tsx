import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import { Scale, X } from 'lucide-react';
import { gradesApi } from '../../features/grades/api';
import { formatDateTimeVN, formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { GradeAppeal } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { GradeBreakdown } from '../../components/forms/GradeBreakdown';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

export function StudentGradesPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [appealOpen, setAppealOpen] = useState(false);
  const [gradeType, setGradeType] = useState<GradeAppeal['grade_type']>('FINAL');
  const [reason, setReason] = useState('');

  const { data } = useQuery({
    queryKey: ['grades', 'me'],
    queryFn: () => gradesApi.getMyGrades(),
  });

  const appealMutation = useMutation({
    mutationFn: () =>
      gradesApi.submitAppeal(data!.current!.id, {
        grade_type: gradeType,
        reason: reason.trim(),
      }),
    onSuccess: () => {
      toast({
        title: 'Đã gửi yêu cầu phúc khảo',
        description: 'Phòng Đào tạo và Khoa sẽ xem xét tạo phiên bản điểm mới nếu hợp lệ.',
        variant: 'success',
      });
      setAppealOpen(false);
      setReason('');
      void queryClient.invalidateQueries({ queryKey: ['grades', 'me'] });
    },
  });

  const current = data?.current ?? null;
  const history = data?.history ?? [];
  const appeals = data?.appeals ?? [];
  const canAppeal = current?.grade_status === 'PUBLISHED';

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bảng điểm & Phúc khảo"
        description="Điểm chưa đủ thành phần hiển thị là 'Chưa đủ dữ liệu'. Yêu cầu phúc khảo chỉ mở khi bảng điểm ở trạng thái Đã công bố (PUBLISHED)."
        actions={
          <Button
            disabled={!canAppeal}
            onClick={() => setAppealOpen(true)}
            title={
              canAppeal
                ? 'Gửi yêu cầu phúc khảo'
                : 'Chỉ được phúc khảo sau khi Phòng Đào tạo công bố điểm (PUBLISHED)'
            }
          >
            <Scale className="h-4 w-4" />
            Gửi yêu cầu phúc khảo
          </Button>
        }
      />

      <GradeBreakdown grade={current} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Lịch sử phiên bản bảng điểm ({history.length})</h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {history.length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có lịch sử phiên bản bảng điểm.</p>
            ) : (
              history.map((g) => (
                <div
                  key={g.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold">
                      Phiên bản #{g.version} {g.is_current ? '(Hiện hành)' : ''}
                    </span>
                    <StatusBadge status={g.grade_status} />
                  </div>
                  <p className="text-slate-600 dark:text-slate-300 tabular-nums">
                    TT: {formatScore(g.tt_score)} · GVHD: {formatScore(g.advisor_score)}
                    {g.reviewer_score != null ? ` · GVPB: ${formatScore(g.reviewer_score)}` : ''} · HĐ:{' '}
                    {formatScore(g.council_score)} · Tổng kết:{' '}
                    <strong>{formatScore(g.final_display_score)}</strong>
                    {g.letter_grade ? ` (${g.letter_grade} · GPA ${g.gpa_4?.toFixed(1) ?? '—'})` : ''}
                  </p>
                  <p className="text-slate-400 tabular-nums">
                    Tính lúc: {formatDateTimeVN(g.calculated_at)}
                  </p>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Đơn phúc khảo đã gửi ({appeals.length})</h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {appeals.length === 0 ? (
              <p className="text-xs text-slate-500">
                Bạn chưa gửi yêu cầu phúc khảo nào.
                {!canAppeal && ' (Chức năng phúc khảo chỉ mở sau khi công bố điểm.)'}
              </p>
            ) : (
              appeals.map((a) => (
                <div
                  key={a.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">Hạng mục: {a.grade_type}</span>
                    <StatusBadge status={a.status} />
                  </div>
                  <p className="text-slate-600 dark:text-slate-300">{a.reason}</p>
                  {a.decision && (
                    <p className="rounded bg-slate-50 dark:bg-slate-950/60 p-2 text-slate-700 dark:text-slate-200">
                      Kết luận: {a.decision}
                    </p>
                  )}
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog.Root open={appealOpen} onOpenChange={setAppealOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <div>
                <Dialog.Title className="text-base font-semibold">
                  Yêu cầu đính chính / Phúc khảo điểm
                </Dialog.Title>
                <Dialog.Description className="mt-1 text-xs text-slate-500">
                  Mọi chỉnh sửa sau khi công bố sẽ tạo phiên bản điểm mới và giữ nguyên lịch sử cũ.
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <div className="mt-4 space-y-4">
              <FormField label="Loại điểm cần phúc khảo">
                <Select
                  value={gradeType}
                  onChange={(e) => setGradeType(e.target.value as GradeAppeal['grade_type'])}
                >
                  <option value="FINAL">Điểm Tổng kết (12 tín chỉ)</option>
                  <option value="INTERNSHIP">Điểm Thực tập (TT)</option>
                  <option value="THESIS">Điểm Đồ án tốt nghiệp (ĐATN)</option>
                </Select>
              </FormField>
              <FormField label="Lý do chi tiết" required>
                <Textarea
                  rows={4}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Nêu rõ căn cứ đối chiếu điểm thành phần..."
                />
              </FormField>
              <div className="flex justify-end gap-2">
                <Dialog.Close asChild>
                  <Button variant="outline">Hủy</Button>
                </Dialog.Close>
                <Button
                  disabled={reason.trim().length < 10}
                  loading={appealMutation.isPending}
                  onClick={() => appealMutation.mutate()}
                >
                  Gửi đơn phúc khảo
                </Button>
              </div>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
