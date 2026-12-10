import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, CheckCircle2, ExternalLink, FileDown, FileSearch } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { filesApi } from '../../features/files/api';
import { VersionPanel } from '../../features/similarity/ReportPanel';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { ReviewerAssignment, ReviewerConclusion, RubricCriterionItem } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { toSafeExternalUrl } from '../../components/common/GithubEvidenceItem';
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
  const [showSimilarity, setShowSimilarity] = useState(false);
  const [openingFileId, setOpeningFileId] = useState<string | null>(null);

  const { data: assignments = [], isLoading, isError, error } = useQuery({
    queryKey: ['reviewer-assignments', 'me'],
    queryFn: () => thesesApi.listReviewerAssignments('me'),
  });

  const stats = useMemo(() => {
    const completed = assignments.filter((a) => a.status === 'COMPLETED' || Boolean(a.evaluation)).length;
    const pending = assignments.filter((a) => a.status !== 'COMPLETED' && a.status !== 'CANCELLED' && !a.evaluation).length;
    return { total: assignments.length, pending, completed };
  }, [assignments]);

  const handleOpenFile = async (fileId: string) => {
    setOpeningFileId(fileId);
    try {
      const ticket = await filesApi.ticket(fileId);
      window.open(ticket.url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      toast({ title: extractApiErrorMessage(err), variant: 'error' });
    } finally {
      setOpeningFileId(null);
    }
  };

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
      setShowSimilarity(false);
      void queryClient.invalidateQueries({ queryKey: ['reviewer-assignments'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const isReviewLocked =
    selected?.status === 'COMPLETED' ||
    selected?.status === 'CANCELLED' ||
    Boolean(selected?.evaluation);
  const selectedGithubUrl = toSafeExternalUrl(selected?.github_url);
  const selectedProductUrl = toSafeExternalUrl(selected?.product_url);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ Phản biện độc lập (Phiếu A2.1 — Rubric 3)"
        description="Giảng viên phản biện độc lập (khác GVHD) chấm 5 tiêu chí × 2,0đ (CLO3.3, CLO4.3–CLO4.6) kèm gợi ý mức A/B/C/D/F và đề xuất điều kiện bảo vệ."
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-slate-500">Tổng hồ sơ được phân công</p>
            <p className="mt-1 text-2xl font-semibold text-slate-900 dark:text-slate-100">{stats.total}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-slate-500">Chờ chấm phản biện</p>
            <p className="mt-1 text-2xl font-semibold text-amber-600 dark:text-amber-400">{stats.pending}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-slate-500">Đã nộp phiếu A2.1</p>
            <p className="mt-1 text-2xl font-semibold text-emerald-600 dark:text-emerald-400">{stats.completed}</p>
          </CardContent>
        </Card>
      </div>

      {isLoading ? (
        <div className="h-36 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
      ) : isError ? (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 dark:border-rose-900 dark:bg-rose-950/50 p-4 text-sm text-rose-700 dark:text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{extractApiErrorMessage(error)}</span>
        </div>
      ) : assignments.length === 0 ? (
        <EmptyState title="Chưa có hồ sơ được phân công phản biện" />
      ) : (
        <div className="space-y-3">
          {assignments.map((r) => {
            const safeGithubUrl = toSafeExternalUrl(r.github_url);
            const safeProductUrl = toSafeExternalUrl(r.product_url);
            return (
            <Card key={r.id}>
              <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1.5 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold">
                      {r.student_name} ({r.student_code})
                    </h3>
                    <StatusBadge status={r.status} />
                    {r.evaluation && <StatusBadge status={r.evaluation.conclusion} />}
                    {r.offering_name && (
                      <span className="text-xs text-slate-500">· {r.offering_name}</span>
                    )}
                  </div>
                  <p className="text-sm text-slate-700 dark:text-slate-200">{r.topic_title}</p>
                  <p className="text-xs text-slate-500">
                    GVHD: {r.advisor_name || 'Chưa cập nhật'}
                    {r.revision_no != null ? ` · Bản nộp #${r.revision_no}` : ''}
                    {r.evaluation?.score != null ? ` · Điểm A2.1: ${formatScore(r.evaluation.score)} / 10` : ''}
                  </p>
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {r.report_file_id && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        loading={openingFileId === r.report_file_id}
                        onClick={() => void handleOpenFile(r.report_file_id!)}
                      >
                        <FileDown className="h-3.5 w-3.5" />
                        {r.report_file_name ? `Báo cáo: ${r.report_file_name}` : 'Tải báo cáo ĐATN'}
                      </Button>
                    )}
                    {r.slide_file_id && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        loading={openingFileId === r.slide_file_id}
                        onClick={() => void handleOpenFile(r.slide_file_id!)}
                      >
                        <FileDown className="h-3.5 w-3.5" />
                        {r.slide_file_name ? `Slide: ${r.slide_file_name}` : 'Tải Slide bảo vệ'}
                      </Button>
                    )}
                    {safeGithubUrl && (
                      <a
                        href={safeGithubUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:bg-slate-50 dark:hover:bg-slate-800"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        Mã nguồn GitHub
                      </a>
                    )}
                    {safeProductUrl && (
                      <a
                        href={safeProductUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:bg-slate-50 dark:hover:bg-slate-800"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        Demo sản phẩm
                      </a>
                    )}
                  </div>
                </div>
                <Button
                  size="sm"
                  onClick={() => {
                    setSelected(r);
                    setShowSimilarity(false);
                    setConclusion(r.evaluation?.conclusion ?? 'ACCEPT');
                    setComments(r.evaluation?.comments ?? '');
                    setRubric(
                      r.evaluation?.rubric_items && r.evaluation.rubric_items.length > 0
                        ? r.evaluation.rubric_items
                        : DEFAULT_REVIEWER_RUBRIC,
                    );
                  }}
                >
                  {r.evaluation
                    ? 'Xem phiếu phản biện'
                    : r.status === 'CANCELLED'
                      ? 'Xem hồ sơ (Đã hủy)'
                      : 'Chấm phản biện'}
                </Button>
              </CardContent>
            </Card>
            );
          })}
        </div>
      )}

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => {
          if (!o) {
            setSelected(null);
            setShowSimilarity(false);
          }
        }}
        title={`Phản biện: ${selected?.student_name ?? ''}`}
        subtitle={selected?.topic_title}
        widthClass="max-w-3xl"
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
              <Button
                variant="outline"
                onClick={() => {
                  setSelected(null);
                  setShowSimilarity(false);
                }}
              >
                Đóng
              </Button>
              <Button
                disabled={isReviewLocked || comments.trim().length < 5}
                loading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {selected.status === 'CANCELLED'
                  ? 'Phân công đã hủy'
                  : isReviewLocked
                    ? 'Đã nộp phiếu phản biện'
                    : 'Nộp phiếu phản biện'}
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-4">
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/40 p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 dark:text-slate-300">
                <span>
                  GVHD: <strong>{selected.advisor_name || 'Chưa cập nhật'}</strong>
                  {selected.revision_no != null ? ` · Phiên bản nộp #${selected.revision_no}` : ''}
                </span>
                {selected.submission_version_id && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setShowSimilarity((v) => !v)}
                  >
                    <FileSearch className="h-3.5 w-3.5" />
                    {showSimilarity ? 'Ẩn kiểm tra tương đồng' : 'Xem báo cáo tương đồng'}
                  </Button>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {selected.report_file_id && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    loading={openingFileId === selected.report_file_id}
                    onClick={() => void handleOpenFile(selected.report_file_id!)}
                  >
                    <FileDown className="h-3.5 w-3.5" />
                    {selected.report_file_name ? `Tải báo cáo: ${selected.report_file_name}` : 'Tải báo cáo ĐATN'}
                  </Button>
                )}
                {selected.slide_file_id && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    loading={openingFileId === selected.slide_file_id}
                    onClick={() => void handleOpenFile(selected.slide_file_id!)}
                  >
                    <FileDown className="h-3.5 w-3.5" />
                    {selected.slide_file_name ? `Tải slide: ${selected.slide_file_name}` : 'Tải Slide bảo vệ'}
                  </Button>
                )}
                {selectedGithubUrl && (
                  <a
                    href={selectedGithubUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    GitHub Repository
                  </a>
                )}
                {selectedProductUrl && (
                  <a
                    href={selectedProductUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    Demo sản phẩm
                  </a>
                )}
              </div>
              {showSimilarity && selected.submission_version_id && (
                <div className="pt-2 border-t border-slate-200 dark:border-slate-800">
                  <VersionPanel
                    key={selected.submission_version_id}
                    versionId={selected.submission_version_id}
                    action="REVIEWER_COMMENT"
                  />
                </div>
              )}
            </div>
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
