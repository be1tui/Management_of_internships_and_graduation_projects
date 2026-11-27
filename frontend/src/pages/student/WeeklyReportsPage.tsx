import React, { useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, GitBranch, Lock, Send } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { weeklyReportSchema, type WeeklyReportValues } from '../../lib/validators';
import { formatDateTimeVN, formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { LateFlagBadge, StatusBadge } from '../../components/common/StatusBadge';
import { EmptyState } from '../../components/common/EmptyState';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { FilePreview } from '../../components/files/FilePreview';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Textarea } from '../../components/ui/input';

export function WeeklyReportsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'student'],
    queryFn: () => thesesApi.listAssignments('student'),
  });
  const activeAssignment = assignments[0] ?? null;

  const { data: weeks = [], isLoading } = useQuery({
    queryKey: ['weekly-calendar', activeAssignment?.id],
    queryFn: () => thesesApi.getWeeklyCalendar(activeAssignment!.id),
    enabled: Boolean(activeAssignment),
  });

  const [selectedWeekNo, setSelectedWeekNo] = useState<number>(1);
  const [evidenceFiles, setEvidenceFiles] = useState<UploadedFileItem[]>([]);
  const [githubUrl, setGithubUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [commitSha, setCommitSha] = useState('');
  const [prUrl, setPrUrl] = useState('');

  const calendarWeeks = useMemo(() => {
    const byNo = new Map(weeks.map((w) => [w.week_no, w]));
    const maxWeek = Math.max(7, ...weeks.map((w) => w.week_no));
    const assignmentDates = activeAssignment as {
      created_at?: string;
      offering_start_at?: string;
    } | null;
    const startRaw = assignmentDates?.created_at ?? assignmentDates?.offering_start_at;
    const baseStart = startRaw ? new Date(startRaw) : new Date();
    return Array.from({ length: maxWeek }, (_, idx) => {
      const weekNo = idx + 1;
      const existing = byNo.get(weekNo);
      if (existing) {
        return {
          ...existing,
          versions: existing.versions ?? [],
        };
      }
      const start = new Date(baseStart.getTime() + idx * 7 * 86400_000);
      const end = new Date(start.getTime() + 6 * 86400_000);
      return {
        id: `virtual-${activeAssignment?.id ?? 'none'}-${weekNo}`,
        assignment_id: activeAssignment?.id ?? '',
        week_no: weekNo,
        week_start: start.toISOString(),
        week_end: end.toISOString(),
        due_at: end.toISOString(),
        status: 'NOT_SUBMITTED' as const,
        is_late: false,
        current_version_id: null,
        versions: [],
      };
    });
  }, [weeks, activeAssignment]);

  const currentWeek = calendarWeeks.find((w) => w.week_no === selectedWeekNo) ?? calendarWeeks[0] ?? null;
  const isApproved = currentWeek?.status === 'APPROVED';

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<WeeklyReportValues>({
    resolver: zodResolver(weeklyReportSchema),
    defaultValues: {
      completed_tasks: '',
      issues: '',
      next_plan: '',
      progress_percent: 60,
    },
  });

  const submitVersionMutation = useMutation({
    mutationFn: (vals: WeeklyReportValues) => {
      const evidences: Array<{
        type: 'FILE' | 'GITHUB';
        file_id?: string;
        github_url?: string;
        branch?: string;
        commit_sha?: string;
        pull_request_url?: string;
      }> = [];
      evidenceFiles.forEach((f) => {
        if (f.file_id) {
          evidences.push({ type: 'FILE', file_id: f.file_id });
        }
      });
      if (githubUrl.trim()) {
        evidences.push({
          type: 'GITHUB',
          github_url: githubUrl.trim(),
          branch: branch.trim() || 'main',
          commit_sha: commitSha.trim() || undefined,
          pull_request_url: prUrl.trim() || undefined,
        });
      }
      return thesesApi.createWeeklyReportVersion(activeAssignment!.id, selectedWeekNo, {
        ...vals,
        evidences,
        submit_now: true,
      });
    },
    onSuccess: () => {
      toast({
        title: `Đã nộp phiên bản mới cho Tuần ${selectedWeekNo}`,
        description: 'Phiên bản trước đó được giữ nguyên bất biến để phục vụ đối chiếu.',
        variant: 'success',
      });
      reset();
      setEvidenceFiles([]);
      setGithubUrl('');
      setCommitSha('');
      setPrUrl('');
      void queryClient.invalidateQueries({ queryKey: ['weekly-calendar'] });
      void queryClient.invalidateQueries({ queryKey: ['weekly-reports'] });
    },
    onError: (err: Error) => {
      toast({ title: 'Không thể nộp báo cáo tuần', description: err.message, variant: 'error' });
    },
  });

  if (!activeAssignment && !isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader title="Báo cáo tuần Đồ án tốt nghiệp" />
        <EmptyState
          title="Chưa có đề tài ĐATN được phân công"
          description="Báo cáo tuần chỉ áp dụng cho Đồ án tốt nghiệp sau khi đề tài được Khoa phê duyệt."
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Báo cáo tuần Đồ án tốt nghiệp"
        description="Lộ trình thực hiện ĐATN gồm 7 tuần tính từ ngày đề tài được Khoa phê duyệt. Mỗi lần nộp tạo một phiên bản bất biến (v1, v2...)."
      />

      {/* Week selector */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5">
        {calendarWeeks.map((w) => {
          const active = w.week_no === selectedWeekNo;
          return (
            <button
              key={w.id}
              type="button"
              onClick={() => setSelectedWeekNo(w.week_no)}
              className={`rounded-xl border p-3 text-left transition-colors cursor-pointer ${
                active
                  ? 'border-indigo-600 bg-indigo-50/70 dark:border-indigo-400 dark:bg-indigo-950/50'
                  : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-xs font-semibold">Tuần {w.week_no}</span>
                {w.is_late && (
                  <span className="text-[10px] font-medium text-rose-600 dark:text-rose-400">
                    Trễ
                  </span>
                )}
              </div>
              <p className="mt-1 text-[11px] text-slate-500 tabular-nums">
                {formatDateVN(w.week_start)} – {formatDateVN(w.week_end)}
              </p>
              <div className="mt-2">
                <StatusBadge status={w.status} />
              </div>
            </button>
          );
        })}
      </div>

      {currentWeek && (
        <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">
          {/* Immutable version history */}
          <Card className="xl:col-span-2">
            <CardHeader>
              <div className="flex items-center gap-2">
                <CalendarDays className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <h2 className="text-sm font-semibold">
                  Lịch sử phiên bản · Tuần {currentWeek.week_no}
                </h2>
              </div>
              <div className="flex items-center gap-1.5">
                <StatusBadge status={currentWeek.status} />
                {currentWeek.is_late && <LateFlagBadge />}
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-xs text-slate-500 tabular-nums">
                Hạn nộp chuẩn: {formatDateTimeVN(currentWeek.due_at)}
              </p>

              {currentWeek.versions.length === 0 ? (
                <p className="text-xs text-slate-500">Chưa có phiên bản nào được nộp ở tuần này.</p>
              ) : (
                [...currentWeek.versions]
                  .sort((a, b) => b.revision_no - a.revision_no)
                  .map((v) => {
                    const isSuperseded = v.id !== currentWeek.current_version_id;
                    return (
                      <div
                        key={v.id}
                        className={`rounded-xl border p-3.5 space-y-2.5 text-xs ${
                          isSuperseded
                            ? 'border-slate-200 dark:border-slate-800 opacity-75 bg-slate-50/50 dark:bg-slate-950/30'
                            : 'border-indigo-200 dark:border-indigo-900 bg-white dark:bg-slate-900'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-1.5">
                            <span className="font-semibold text-slate-900 dark:text-slate-100">
                              Phiên bản v{v.revision_no}
                            </span>
                            {isSuperseded && (
                              <span className="rounded bg-slate-200 dark:bg-slate-800 px-1.5 py-0.5 text-[10px]">
                                Đã thay thế (chỉ đọc)
                              </span>
                            )}
                            {v.is_late && <LateFlagBadge />}
                          </div>
                          <span className="text-slate-400 tabular-nums">
                            {formatDateTimeVN(v.submitted_at)}
                          </span>
                        </div>

                        <div className="space-y-1">
                          <p>
                            <strong>Đã hoàn thành:</strong> {v.completed_tasks}
                          </p>
                          <p>
                            <strong>Khó khăn:</strong> {v.issues}
                          </p>
                          <p>
                            <strong>Kế hoạch tiếp:</strong> {v.next_plan}
                          </p>
                          <p className="tabular-nums">
                            <strong>Tiến độ ước tính:</strong> {v.progress_percent}%
                          </p>
                        </div>

                        {v.evidences.length > 0 && (
                          <div className="space-y-1.5 pt-1">
                            {v.evidences.map((ev) =>
                              ev.type === 'FILE' && ev.file_name ? (
                                <FilePreview key={ev.id} fileId={ev.file_id ?? undefined} fileName={ev.file_name} />
                              ) : (
                                <div
                                  key={ev.id}
                                  className="flex items-center gap-2 rounded-lg bg-slate-50 dark:bg-slate-950/60 px-2.5 py-1.5"
                                >
                                  <GitBranch className="h-3.5 w-3.5 text-indigo-500 shrink-0" />
                                  <span className="truncate font-mono">{ev.github_url}</span>
                                  {ev.commit_sha && (
                                    <span className="text-slate-400">@{ev.commit_sha}</span>
                                  )}
                                </div>
                              ),
                            )}
                          </div>
                        )}

                        {v.reviews.map((rev) => (
                          <div
                            key={rev.id}
                            className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 p-2.5 space-y-1"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold">{rev.reviewer_name}</span>
                              <StatusBadge status={rev.decision} />
                            </div>
                            <p className="text-slate-700 dark:text-slate-300">{rev.comment}</p>
                            {rev.revision_due_at && (
                              <p className="text-[11px] text-amber-700 dark:text-amber-300 tabular-nums">
                                Hạn sửa lại: {formatDateTimeVN(rev.revision_due_at)}
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    );
                  })
              )}
            </CardContent>
          </Card>

          {/* Create new immutable version */}
          <Card className="xl:col-span-3">
            <CardHeader>
              <h2 className="text-sm font-semibold">
                Nộp phiên bản mới · Tuần {currentWeek.week_no} (v{currentWeek.versions.length + 1})
              </h2>
            </CardHeader>
            <CardContent>
              {isApproved ? (
                <div className="flex items-start gap-2.5 rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 p-4 text-sm text-emerald-800 dark:text-emerald-300">
                  <Lock className="h-4 w-4 mt-0.5 shrink-0" />
                  <div>
                    <p className="font-semibold">Báo cáo tuần đã được GVHD phê duyệt đạt</p>
                    <p className="mt-1 text-xs">
                      Bạn không cần nộp thêm phiên bản mới cho tuần này.
                    </p>
                  </div>
                </div>
              ) : (
                <form
                  onSubmit={handleSubmit((vals) => submitVersionMutation.mutate(vals))}
                  className="space-y-4"
                >
                  <FormField
                    label="Công việc đã hoàn thành trong tuần"
                    error={errors.completed_tasks?.message}
                    required
                  >
                    <Textarea
                      rows={3}
                      placeholder="Liệt kê các module, tài liệu, thí nghiệm đã hoàn thành..."
                      {...register('completed_tasks')}
                    />
                  </FormField>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <FormField label="Khó khăn / Vướng mắc" error={errors.issues?.message} required>
                      <Textarea rows={2} {...register('issues')} />
                    </FormField>
                    <FormField label="Kế hoạch tuần tiếp theo" error={errors.next_plan?.message} required>
                      <Textarea rows={2} {...register('next_plan')} />
                    </FormField>
                  </div>

                  <FormField
                    label="Tiến độ hoàn thành đồ án (%)"
                    error={errors.progress_percent?.message}
                    required
                  >
                    <Input
                      type="number"
                      min={0}
                      max={100}
                      className="w-36"
                      {...register('progress_percent', { valueAsNumber: true })}
                    />
                  </FormField>

                  <FileUploadDropzone
                    category="WEEKLY_EVIDENCE"
                    label="Minh chứng tệp đính kèm (PDF, DOCX, ảnh, ZIP)"
                    multiple
                    files={evidenceFiles}
                    onChange={setEvidenceFiles}
                  />

                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
                    <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                      Minh chứng GitHub / Commit (tùy chọn)
                    </p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <FormField label="Repository URL">
                        <Input
                          placeholder="https://github.com/org/repo"
                          value={githubUrl}
                          onChange={(e) => setGithubUrl(e.target.value)}
                        />
                      </FormField>
                      <FormField label="Branch">
                        <Input value={branch} onChange={(e) => setBranch(e.target.value)} />
                      </FormField>
                      <FormField label="Commit SHA">
                        <Input
                          placeholder="9f81c2b"
                          value={commitSha}
                          onChange={(e) => setCommitSha(e.target.value)}
                        />
                      </FormField>
                      <FormField label="Pull Request URL">
                        <Input
                          placeholder="https://github.com/org/repo/pull/12"
                          value={prUrl}
                          onChange={(e) => setPrUrl(e.target.value)}
                        />
                      </FormField>
                    </div>
                  </div>

                  <div className="flex justify-end">
                    <Button type="submit" loading={submitVersionMutation.isPending}>
                      <Send className="h-4 w-4" />
                      Nộp phiên bản v{currentWeek.versions.length + 1}
                    </Button>
                  </div>
                </form>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
