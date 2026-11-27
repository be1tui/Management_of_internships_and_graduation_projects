import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { GitBranch, Lock } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { WeeklyReport, WeeklyReviewDecision } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { LateFlagBadge, StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { FilePreview } from '../../components/files/FilePreview';
import { EmptyState } from '../../components/common/EmptyState';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

export function AdvisorWeeklyReportsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<WeeklyReport | null>(null);
  const [decision, setDecision] = useState<WeeklyReviewDecision>('APPROVED');
  const [comment, setComment] = useState('');

  const { data: reports = [] } = useQuery({
    queryKey: ['weekly-reports', 'advisor'],
    queryFn: () => thesesApi.listWeeklyReports('advisor'),
  });

  const reviewMutation = useMutation({
    mutationFn: ({ versionId }: { versionId: string }) =>
      thesesApi.reviewWeeklyVersion(versionId, {
        decision,
        comment: comment.trim(),
      }),
    onSuccess: (updated) => {
      toast({ title: 'Đã lưu nhận xét báo cáo tuần', variant: 'success' });
      setSelected(updated);
      setComment('');
      void queryClient.invalidateQueries({ queryKey: ['weekly-reports'] });
      void queryClient.invalidateQueries({ queryKey: ['weekly-calendar'] });
    },
    onError: (err: Error) => {
      toast({ title: 'Không thể lưu nhận xét', description: err.message, variant: 'error' });
    },
  });

  const selectedVersions = selected?.versions ?? [];
  const currentVersion =
    selectedVersions.find((v) => v.id === selected?.current_version_id) ??
    selectedVersions[selectedVersions.length - 1] ??
    null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nhận xét báo cáo tuần Đồ án tốt nghiệp"
        description="GVHD chỉ nhận xét trên phiên bản hiện hành (current_version_id). Các phiên bản cũ đã thay thế được khóa ở chế độ chỉ đọc."
      />

      {reports.length === 0 ? (
        <EmptyState title="Chưa có báo cáo tuần nào từ sinh viên" />
      ) : (
      <div className="space-y-3">
        {reports.map((w) => {
          const versions = w.versions ?? [];
          const latest =
            versions.find((v) => v.id === w.current_version_id) ??
            versions[versions.length - 1];
          return (
            <Card key={w.id}>
              <CardContent className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold">
                      Tuần {w.week_no} · {w.student_name} ({w.student_code})
                    </span>
                    <StatusBadge status={w.status} />
                    {w.is_late && <LateFlagBadge />}
                  </div>
                  <p className="text-xs text-slate-500 truncate">{w.topic_title}</p>
                  {latest && (
                    <p className="text-xs text-slate-600 dark:text-slate-300 tabular-nums">
                      Phiên bản hiện hành: v{latest.revision_no} · Tiến độ {latest.progress_percent}% · Nộp lúc{' '}
                      {formatDateTimeVN(latest.submitted_at)}
                    </p>
                  )}
                </div>
                <Button
                  size="sm"
                  variant={w.status === 'SUBMITTED' ? 'primary' : 'outline'}
                  onClick={() => {
                    setSelected(w);
                    setDecision('APPROVED');
                    setComment('');
                  }}
                >
                  Xem & Nhận xét
                </Button>
              </CardContent>
            </Card>
          );
        })}
      </div>
      )}

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={selected ? `Tuần ${selected.week_no} · ${selected.student_name}` : ''}
        subtitle={selected?.topic_title}
      >
        {selected && (
          <div className="space-y-5">
            {currentVersion && (
              <div className="rounded-xl border border-indigo-200 dark:border-indigo-900 p-4 space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm">
                    Phiên bản hiện hành v{currentVersion.revision_no}
                  </span>
                  {currentVersion.is_late && <LateFlagBadge />}
                </div>
                <p>
                  <strong>Đã hoàn thành:</strong> {currentVersion.completed_tasks}
                </p>
                <p>
                  <strong>Vướng mắc:</strong> {currentVersion.issues}
                </p>
                <p>
                  <strong>Kế hoạch tiếp theo:</strong> {currentVersion.next_plan}
                </p>
                <p className="tabular-nums">
                  <strong>Tiến độ:</strong> {currentVersion.progress_percent}%
                </p>

                {currentVersion.evidences.map((ev) =>
                  ev.type === 'FILE' && ev.file_name ? (
                    <FilePreview key={ev.id} fileId={ev.file_id ?? undefined} fileName={ev.file_name} />
                  ) : (
                    <div
                      key={ev.id}
                      className="flex items-center gap-2 rounded-lg bg-slate-50 dark:bg-slate-950/60 px-2.5 py-1.5"
                    >
                      <GitBranch className="h-3.5 w-3.5 text-indigo-500 shrink-0" />
                      <span className="truncate font-mono">{ev.github_url}</span>
                    </div>
                  ),
                )}

                <div className="border-t border-slate-200 dark:border-slate-800 pt-3 space-y-3">
                  <FormField label="Quyết định đánh giá tuần">
                    <Select
                      value={decision}
                      onChange={(e) => setDecision(e.target.value as WeeklyReviewDecision)}
                    >
                      <option value="APPROVED">Đạt yêu cầu (APPROVED)</option>
                      <option value="NEEDS_REVISION">Yêu cầu sửa lại (NEEDS_REVISION)</option>
                      <option value="REJECTED">Không đạt tuần này (REJECTED)</option>
                    </Select>
                  </FormField>
                  <FormField label="Nhận xét chi tiết gửi sinh viên" required>
                    <Textarea
                      rows={3}
                      value={comment}
                      onChange={(e) => setComment(e.target.value)}
                      placeholder="Nhập góp ý chuyên môn và hướng dẫn cho tuần tới..."
                    />
                  </FormField>
                  <Button
                    className="w-full"
                    disabled={comment.trim().length < 5}
                    loading={reviewMutation.isPending}
                    onClick={() => reviewMutation.mutate({ versionId: currentVersion.id })}
                  >
                    Lưu nhận xét trên phiên bản v{currentVersion.revision_no}
                  </Button>
                </div>
              </div>
            )}

            {/* Superseded versions - Read only */}
            {selected.versions.filter((v) => v.id !== currentVersion?.id).length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Lock className="h-3.5 w-3.5" />
                  Phiên bản cũ đã thay thế (Không thể nhận xét lại)
                </p>
                {selected.versions
                  .filter((v) => v.id !== currentVersion?.id)
                  .map((old) => (
                    <div
                      key={old.id}
                      className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/40 p-3 text-xs opacity-80 space-y-1"
                    >
                      <div className="flex justify-between">
                        <span className="font-semibold">Phiên bản v{old.revision_no}</span>
                        <span className="text-slate-400 tabular-nums">
                          {formatDateTimeVN(old.submitted_at)}
                        </span>
                      </div>
                      <p>{old.completed_tasks}</p>
                    </div>
                  ))}
              </div>
            )}
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
