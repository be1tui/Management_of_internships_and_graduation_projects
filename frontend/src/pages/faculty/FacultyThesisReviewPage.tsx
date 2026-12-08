import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FileCheck2, ShieldAlert, ShieldCheck, UserCheck, XCircle } from 'lucide-react';
import { thesesApi, type FacultyReviewBoardItem } from '../../features/theses/api';
import { defensesApi } from '../../features/defenses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select, Textarea } from '../../components/ui/input';

export function FacultyThesisReviewPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [offeringId, setOfferingId] = useState('');
  const [reviewerByAssignment, setReviewerByAssignment] = useState<Record<string, string>>({});
  const [reasonBySubmission, setReasonBySubmission] = useState<Record<string, string>>({});
  const [eligibilityReasonById, setEligibilityReasonById] = useState<Record<string, string>>({});

  const { data: offerings = [] } = useQuery({
    queryKey: ['defense-offerings'],
    queryFn: () => defensesApi.listOfferings(),
  });

  const { data: board = [], isLoading } = useQuery({
    queryKey: ['faculty-review-board', offeringId],
    queryFn: () => thesesApi.getFacultyReviewBoard(offeringId || undefined),
  });

  const { data: reviewers = [] } = useQuery({
    queryKey: ['thesis-staff', 'REVIEWER'],
    queryFn: () => thesesApi.listStaffByRole('REVIEWER'),
  });

  const invalidateBoard = () => {
    void queryClient.invalidateQueries({ queryKey: ['faculty-review-board'] });
    void queryClient.invalidateQueries({ queryKey: ['thesis-assignments'] });
    void queryClient.invalidateQueries({ queryKey: ['reviewer-assignments'] });
  };

  const verifyMutation = useMutation({
    mutationFn: ({
      submissionId,
      decision,
      reason,
    }: {
      submissionId: string;
      decision: 'VERIFIED' | 'CHANGES_REQUESTED';
      reason: string;
    }) => thesesApi.verifyThesisSubmission(submissionId, { decision, reason }),
    onSuccess: (_data, vars) => {
      toast({
        title:
          vars.decision === 'VERIFIED'
            ? 'Đã xác minh hồ sơ ĐATN cuối kỳ'
            : 'Đã yêu cầu sinh viên chỉnh sửa hồ sơ ĐATN',
        variant: 'success',
      });
      invalidateBoard();
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const assignReviewerMutation = useMutation({
    mutationFn: ({ assignmentId, reviewerId }: { assignmentId: string; reviewerId: string }) =>
      thesesApi.assignReviewer(assignmentId, reviewerId),
    onSuccess: () => {
      toast({ title: 'Đã phân công Giảng viên phản biện độc lập', variant: 'success' });
      invalidateBoard();
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const eligibilityMutation = useMutation({
    mutationFn: ({
      assignmentId,
      defense_eligibility,
      reason,
    }: {
      assignmentId: string;
      defense_eligibility: 'READY' | 'NOT_READY';
      reason: string;
    }) => thesesApi.setDefenseEligibility(assignmentId, { defense_eligibility, reason }),
    onSuccess: (_data, vars) => {
      toast({
        title:
          vars.defense_eligibility === 'READY'
            ? 'Sinh viên đã qua Cổng READY — sẵn sàng xếp lịch bảo vệ'
            : 'Đã thu hồi trạng thái READY',
        variant: 'success',
      });
      invalidateBoard();
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const readyCount = useMemo(
    () => board.filter((item) => item.defense_eligibility === 'READY').length,
    [board],
  );

  const renderCheck = (passed: boolean, label: string) => (
    <span
      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ${
        passed
          ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
          : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
      }`}
    >
      {passed ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3 text-rose-500" />}
      {label}
    </span>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Xác minh ĐATN cuối kỳ, Phân công GVPB & Cổng READY"
        description="Khoa kiểm tra 4 điều kiện cứng (Điểm TT APPROVED, Hồ sơ ĐATN VERIFIED, GVHD A1.2 READY, GVPB A2.1 ACCEPT) trước khi mở khóa Cổng READY để xếp lịch Hội đồng."
        actions={
          <div className="min-w-[240px]">
            <Select value={offeringId} onChange={(e) => setOfferingId(e.target.value)}>
              <option value="">Tất cả đợt học phần</option>
              {offerings.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </Select>
          </div>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-200 dark:border-indigo-900 bg-indigo-50/60 dark:bg-indigo-950/30 p-4 text-xs text-indigo-900 dark:text-indigo-200">
        <span className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 shrink-0" />
          Tổng cộng <strong>{board.length}</strong> đề tài ĐATN · Đã đạt Cổng READY:{' '}
          <strong>{readyCount}</strong> · Tổng GVPB khả dụng: <strong>{reviewers.length}</strong>
        </span>
      </div>

      {isLoading ? (
        <div className="h-40 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
      ) : board.length === 0 ? (
        <Card>
          <CardContent className="p-6 text-sm text-slate-500">
            Chưa có phân công ĐATN nào thuộc phạm vi quản lý.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {board.map((row: FacultyReviewBoardItem) => {
            const subReason = reasonBySubmission[row.id] ?? 'Hồ sơ nộp cuối kỳ hợp lệ';
            const eligReason = eligibilityReasonById[row.id] ?? 'Đủ 4 điều kiện xét bảo vệ ĐATN';
            const availableReviewers = reviewers.filter((r) => r.id !== row.advisor_id);
            const selectedRevId =
              reviewerByAssignment[row.id] ?? row.reviewer_id ?? availableReviewers[0]?.id ?? '';

            return (
              <Card key={row.id}>
                <CardHeader>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {row.student_name} ({row.student_code})
                      </h3>
                      <StatusBadge status={row.defense_eligibility} />
                      <span className="text-xs text-slate-500">{row.offering_name}</span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">
                      Đề tài: <strong>{row.topic_title}</strong> · GVHD: {row.advisor_name}
                      {row.reviewer_name ? ` · GVPB: ${row.reviewer_name}` : ''}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {renderCheck(
                      row.gate_checks.internship_approved,
                      `TT A1.1 ${row.internship_score != null ? `(${formatScore(row.internship_score)})` : ''}`,
                    )}
                    {renderCheck(row.gate_checks.final_submission_verified, 'Hồ sơ ĐATN VERIFIED')}
                    {renderCheck(
                      row.gate_checks.advisor_ready,
                      `GVHD A1.2 ${row.advisor_score != null ? `(${formatScore(row.advisor_score)})` : ''}`,
                    )}
                    {row.gate_checks.reviewer_required &&
                      renderCheck(
                        row.gate_checks.reviewer_accepted,
                        `GVPB A2.1 ${row.reviewer_score != null ? `(${formatScore(row.reviewer_score)})` : ''}`,
                      )}
                  </div>
                </CardHeader>

                <CardContent className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
                  {/* Box 1: Verify Final Thesis Submission */}
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-2">
                    <p className="font-semibold flex items-center gap-1.5">
                      <FileCheck2 className="h-3.5 w-3.5 text-indigo-600" />
                      1. Xác minh hồ sơ ĐATN cuối kỳ
                    </p>
                    {row.submission_id ? (
                      <>
                        <p className="text-slate-600 dark:text-slate-300">
                          Lần nộp #{row.submission_revision_no ?? 1} · Trạng thái:{' '}
                          <StatusBadge status={row.submission_status ?? 'SUBMITTED'} />
                        </p>
                        {row.submission_report_file_name && (
                          <p className="truncate text-slate-500">File: {row.submission_report_file_name}</p>
                        )}
                        {row.submission_status !== 'VERIFIED' && (
                          <>
                            <Textarea
                              rows={2}
                              value={subReason}
                              onChange={(e) =>
                                setReasonBySubmission((prev) => ({ ...prev, [row.id]: e.target.value }))
                              }
                              placeholder="Lý do xác minh / yêu cầu chỉnh sửa..."
                            />
                            <div className="flex flex-wrap gap-2">
                              <Button
                                size="sm"
                                disabled={!subReason.trim()}
                                loading={verifyMutation.isPending}
                                onClick={() =>
                                  verifyMutation.mutate({
                                    submissionId: row.submission_id!,
                                    decision: 'VERIFIED',
                                    reason: subReason.trim(),
                                  })
                                }
                              >
                                Xác minh ĐATN
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={!subReason.trim()}
                                loading={verifyMutation.isPending}
                                onClick={() =>
                                  verifyMutation.mutate({
                                    submissionId: row.submission_id!,
                                    decision: 'CHANGES_REQUESTED',
                                    reason: subReason.trim(),
                                  })
                                }
                              >
                                Yêu cầu sửa
                              </Button>
                            </div>
                          </>
                        )}
                      </>
                    ) : (
                      <p className="text-slate-500">Sinh viên chưa nộp hồ sơ ĐATN cuối kỳ.</p>
                    )}
                  </div>

                  {/* Box 2: Independent Reviewer Assignment */}
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-2">
                    <p className="font-semibold flex items-center gap-1.5">
                      <UserCheck className="h-3.5 w-3.5 text-indigo-600" />
                      2. Phân công GVPB độc lập (≠ GVHD)
                    </p>
                    {!row.reviewer_required ? (
                      <p className="text-slate-500">Đợt học phần này không bắt buộc phản biện độc lập.</p>
                    ) : (
                      <>
                        {row.reviewer_assignment_id ? (
                          <p className="text-slate-600 dark:text-slate-300">
                            Đã phân công: <strong>{row.reviewer_name}</strong> · Kết luận:{' '}
                            <StatusBadge status={row.reviewer_conclusion ?? row.reviewer_assignment_status ?? 'ASSIGNED'} />
                          </p>
                        ) : (
                          <p className="text-slate-500">Chưa có giảng viên phản biện.</p>
                        )}
                        <FormField label="Chọn Giảng viên phản biện">
                          <Select
                            value={selectedRevId}
                            disabled={Boolean(row.reviewer_assignment_id)}
                            onChange={(e) =>
                              setReviewerByAssignment((prev) => ({ ...prev, [row.id]: e.target.value }))
                            }
                          >
                            <option value="">Chọn giảng viên có vai trò REVIEWER</option>
                            {availableReviewers.map((rv) => (
                              <option key={rv.id} value={rv.id}>
                                {rv.full_name} ({rv.staff_code})
                              </option>
                            ))}
                          </Select>
                        </FormField>
                        {!row.reviewer_assignment_id && (
                          <Button
                            size="sm"
                            disabled={!selectedRevId}
                            loading={assignReviewerMutation.isPending}
                            onClick={() =>
                              assignReviewerMutation.mutate({
                                assignmentId: row.id,
                                reviewerId: selectedRevId,
                              })
                            }
                          >
                            Phân công GVPB
                          </Button>
                        )}
                      </>
                    )}
                  </div>

                  {/* Box 3: Hard Gate 1 READY */}
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-2">
                    <p className="font-semibold flex items-center gap-1.5">
                      <ShieldAlert className="h-3.5 w-3.5 text-indigo-600" />
                      3. Cổng 1: Xét điều kiện bảo vệ (READY)
                    </p>
                    {!row.gate_checks.all_passed && (
                      <ul className="list-disc list-inside text-[11px] text-rose-600 dark:text-rose-400 space-y-0.5">
                        {row.gate_checks.missing_reasons.map((m, idx) => (
                          <li key={idx}>{m}</li>
                        ))}
                      </ul>
                    )}
                    <Input
                      value={eligReason}
                      onChange={(e) =>
                        setEligibilityReasonById((prev) => ({ ...prev, [row.id]: e.target.value }))
                      }
                      placeholder="Ghi chú quyết định điều kiện bảo vệ..."
                    />
                    <div className="flex flex-wrap gap-2">
                      {row.defense_eligibility !== 'READY' ? (
                        <Button
                          size="sm"
                          disabled={!row.gate_checks.all_passed || eligReason.trim().length < 5}
                          loading={eligibilityMutation.isPending}
                          onClick={() =>
                            eligibilityMutation.mutate({
                              assignmentId: row.id,
                              defense_eligibility: 'READY',
                              reason: eligReason.trim(),
                            })
                          }
                        >
                          Mở Cổng READY
                        </Button>
                      ) : (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={eligReason.trim().length < 5}
                          loading={eligibilityMutation.isPending}
                          onClick={() =>
                            eligibilityMutation.mutate({
                              assignmentId: row.id,
                              defense_eligibility: 'NOT_READY',
                              reason: eligReason.trim(),
                            })
                          }
                        >
                          Thu hồi READY
                        </Button>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
