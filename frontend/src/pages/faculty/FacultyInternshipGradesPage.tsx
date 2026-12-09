import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ShieldCheck } from 'lucide-react';
import { internshipsApi, type EnrichedPlacement } from '../../features/internships/api';
import { InternshipGradeApproval } from '../../features/internships/InternshipGradeApproval';
import { extractApiErrorMessage } from '../../lib/api-client';
import type { InternshipSubmission } from '../../types';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import {
  isOfferingArchivedStatus,
  OfferingFilterBar,
  useOfferingFilter,
} from '../../components/common/OfferingFilterBar';
import { StatusBadge, UnverifiedBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { FilePreview } from '../../components/files/FilePreview';
import { PrintableEvaluationSheet } from '../../components/print/PrintableEvaluationSheet';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { FormField, Input } from '../../components/ui/input';

export function FacultyInternshipGradesPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<EnrichedPlacement | null>(null);
  const [decision, setDecision] = useState<{ submission: InternshipSubmission; action: 'VERIFIED' | 'CHANGES_REQUESTED' } | null>(null);
  const [officialScore, setOfficialScore] = useState('');
  const [evaluatorName, setEvaluatorName] = useState('');
  const [evaluationDecision, setEvaluationDecision] = useState<{ row: EnrichedPlacement; action: 'VERIFIED' | 'CHANGES_REQUESTED'; score: string; name: string } | null>(null);

  const {
    offeringId,
    setOfferingId,
    includeArchived,
    setIncludeArchived,
    offerings,
    isReadOnly,
  } = useOfferingFilter();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const { data: response, error, isFetching } = useQuery({
    queryKey: ['placements', 'faculty', page, search, offeringId, includeArchived],
    queryFn: () =>
      internshipsApi.placementPage('faculty', {
        page,
        page_size: 20,
        search,
        offering_id: offeringId || undefined,
        include_archived: includeArchived || undefined,
      }),
  });
  const placements = response?.data ?? [];

  const verifySubMutation = useMutation({
    mutationFn: ({
      submission,
      decision,
      reason,
    }: {
      submission: InternshipSubmission;
      decision: 'VERIFIED' | 'CHANGES_REQUESTED';
      reason: string;
    }) => {
      if (!submission.revision) throw new Error('Tải lại hồ sơ trước khi quyết định.');
      return internshipsApi.verifySubmission(submission.id, { decision, reason, expected_revision: submission.revision });
    },
    onSuccess: () => {
      toast({ title: 'Đã cập nhật xác minh hồ sơ thực tập', variant: 'success' });
      setDecision(null);
      setSelected(null);
      void queryClient.invalidateQueries({ queryKey: ['placements'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const verifyEvaluationMutation = useMutation({
    mutationFn: ({ snapshot, reason }: { snapshot: NonNullable<typeof evaluationDecision>; reason: string }) => {
      const evaluation = snapshot.row.company_evaluation;
      const submission = snapshot.row.submission;
      if (!evaluation?.revision || !submission?.revision) throw new Error('Cần tải lại đúng phiếu và phiên bản hồ sơ.');
      return internshipsApi.verifyCompanyEvaluation(evaluation.id, {
        decision: snapshot.action, expected_revision: evaluation.revision, expected_submission_revision: submission.revision, reason,
        score: snapshot.action === 'VERIFIED' ? snapshot.score : undefined,
        evaluator_name: snapshot.action === 'VERIFIED' ? snapshot.name : undefined,
      });
    },
    onSuccess: () => {
      toast({ title: 'Đã ghi quyết định đối chiếu phiếu DN', description: 'Chưa phê duyệt điểm Thực tập hoặc công bố điểm.', variant: 'success' });
      setEvaluationDecision(null); setSelected(null); setOfficialScore(''); setEvaluatorName('');
      void queryClient.invalidateQueries({ queryKey: ['placements'] });
      void queryClient.invalidateQueries({ queryKey: ['internship-history'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const columns: DataColumn<EnrichedPlacement>[] = [
    {
      key: 'student_name',
      header: 'Sinh viên',
      render: (r) => (
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.student_name}</p>
          <p className="text-xs text-slate-500">
            {r.student_code} · {r.enterprise_name}
          </p>
        </div>
      ),
    },
    {
      key: 'submission',
      header: 'Hồ sơ cuối kỳ',
      render: (r) =>
        r.submission ? (
          <StatusBadge status={r.submission.status} />
        ) : (
          <StatusBadge status="PENDING" customLabel="Chưa nộp" />
        ),
    },
    {
      key: 'company_eval',
      header: 'Phiếu đánh giá DN',
      render: (r) =>
        r.company_evaluation ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <StatusBadge status={r.company_evaluation.status} />
            {r.company_evaluation.uploaded_by_role === 'STUDENT' &&
              r.company_evaluation.status !== 'VERIFIED' && <UnverifiedBadge />}
          </div>
        ) : (
          <span className="text-xs text-slate-400">Chưa có</span>
        ),
    },
    {
      key: 'score',
      header: 'Điểm TT (40%)',
      align: 'right',
      render: (r) => (
        <span className="text-xs font-semibold tabular-nums">
          {formatScore(r.internship_grade?.score)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Thao tác',
      align: 'right',
      render: (r) => (
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            setSelected(r);
            setOfficialScore(
              r.company_evaluation?.score != null ? String(r.company_evaluation.score) : '',
            );
            setEvaluatorName(r.company_evaluation?.evaluator_name ?? '');
          }}
        >
          Đối chiếu hồ sơ
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Xác minh hồ sơ & Điểm Thực tập"
        description="Khoa đối chiếu báo cáo cuối kỳ, minh chứng và xác minh phiếu đánh giá (đặc biệt phiếu do sinh viên tự tải lên) trước khi chốt điểm Thực tập."
      />

      <OfferingFilterBar
        offeringId={offeringId}
        onOfferingChange={(id) => {
          setOfferingId(id);
          setPage(1);
        }}
        includeArchived={includeArchived}
        onIncludeArchivedChange={(checked) => {
          setIncludeArchived(checked);
          setPage(1);
        }}
        offerings={offerings}
        isReadOnly={isReadOnly}
      />

      <DataTable
        data={placements}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên hoặc doanh nghiệp..."
        pageSize={20}
        server={{ page, total: response?.meta?.total ?? 0, search, sortKey: null, sortDir: 'asc', isLoading: isFetching, error: error ? extractApiErrorMessage(error) : null, onPageChange: setPage, onSearchChange: (value) => { setSearch(value); setPage(1); }, onSortChange: () => {} }}
      />

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Xác minh Thực tập: ${selected?.student_name ?? ''}`}
        subtitle={selected?.enterprise_name}
      >
        {selected && (
          <div className="space-y-5 text-xs">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm">1. Hồ sơ báo cáo cuối kỳ</span>
                {selected.submission && <StatusBadge status={selected.submission.status} />}
              </div>
              {selected.submission ? (
                <>
                  <FilePreview
                    fileId={selected.submission.report_file_id}
                    mimeType={selected.submission.report_mime_type}
                    fileName={selected.submission.report_file_name}
                    sizeBytes={selected.submission.report_size_bytes}
                  />
                  {selected.submission.evidences.map((ev) => <div key={ev.id}>{ev.file_id ? <FilePreview fileId={ev.file_id} fileName={ev.file_name ?? 'Tệp minh chứng'} mimeType={ev.mime_type} sizeBytes={ev.size_bytes} /> : <a href={ev.url ?? undefined} target="_blank" rel="noreferrer">{ev.description || ev.url}</a>}</div>)}
                  {selected.submission.status === 'SUBMITTED' && !(isReadOnly || isOfferingArchivedStatus(selected.offering_status)) && (
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        loading={verifySubMutation.isPending}
                        onClick={() =>
                          setDecision({ submission: selected.submission!, action: 'VERIFIED' })
                        }
                      >
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Xác minh hồ sơ đạt
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setDecision({ submission: selected.submission!, action: 'CHANGES_REQUESTED' })}
                      >
                        Yêu cầu nộp lại
                      </Button>
                    </div>
                  )}
                </>
              ) : (
                <p className="text-slate-500">Sinh viên chưa nộp hồ sơ cuối kỳ.</p>
              )}
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm">2. Phiếu đánh giá Doanh nghiệp</span>
                {selected.company_evaluation && (
                  <div className="flex items-center gap-1.5">
                    <StatusBadge status={selected.company_evaluation.status} />
                    {selected.company_evaluation.uploaded_by_role === 'STUDENT' &&
                      selected.company_evaluation.status !== 'VERIFIED' && <UnverifiedBadge />}
                  </div>
                )}
              </div>

              {selected.company_evaluation ? (
                <>
                  <FilePreview fileId={selected.company_evaluation.signed_file_id} fileName={selected.company_evaluation.signed_file_name} mimeType={selected.company_evaluation.signed_mime_type} sizeBytes={selected.company_evaluation.signed_size_bytes} />
                  <p>Điểm sinh viên tự khai: {selected.company_evaluation.self_declared_score ?? 'Chưa khai'}. Đối chiếu hồ sơ không tự xác nhận điểm.</p>
                  {selected.company_evaluation.status === 'SUBMITTED' && selected.company_evaluation.score != null && (
                    <p>Điểm do DN liên kết gửi: {formatScore(selected.company_evaluation.score)} · Người đánh giá: {selected.company_evaluation.evaluator_name ?? '—'}</p>
                  )}
                  {selected.company_evaluation.status === 'VERIFIED' && <p>Điểm trên phiếu đã đối chiếu: {formatScore(selected.company_evaluation.score)} · Người đánh giá: {selected.company_evaluation.evaluator_name}</p>}
                  {(() => {
                    const rj = selected.company_evaluation?.rubric_json as
                      | {
                          items?: Array<{
                            criterion_code?: string;
                            criterion?: string;
                            label?: string;
                            max_score?: number;
                            score?: number;
                            achieved?: boolean;
                            clo_required?: boolean;
                          }>;
                          outstanding_achievements?: string;
                          limitations?: string;
                        }
                      | undefined;
                    const items = rj?.items ?? [];
                    if (!items.length && !rj?.outstanding_achievements && !rj?.limitations) return null;
                    return (
                      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-2.5 space-y-1.5 text-xs">
                        {items.length > 0 && (
                          <>
                            <p className="font-semibold text-slate-700 dark:text-slate-200">
                              Chi tiết phiếu chấm A1.1 ({items.filter((it) => it.achieved || Number(it.score ?? 0) > 0).length}/{items.length} tiêu chí đạt)
                            </p>
                            <ul className="space-y-1 max-h-40 overflow-y-auto pr-1">
                              {items.map((it, idx) => {
                                const passedItem = Boolean(it.achieved) || Number(it.score ?? 0) > 0;
                                return (
                                  <li key={`${it.criterion_code ?? idx}-${idx}`} className="flex items-center justify-between gap-2">
                                    <span className="text-slate-600 dark:text-slate-300">
                                      {it.criterion_code ? `[${it.criterion_code}] ` : ''}
                                      {it.criterion ?? it.label ?? `Tiêu chí ${idx + 1}`}
                                      {it.clo_required ? ' (*)' : ''}
                                    </span>
                                    <span className={passedItem ? 'font-medium text-emerald-600 dark:text-emerald-400 shrink-0' : 'font-medium text-rose-600 dark:text-rose-400 shrink-0'}>
                                      {passedItem ? `Đạt (${it.score ?? it.max_score ?? 1})` : 'Không đạt (0)'}
                                    </span>
                                  </li>
                                );
                              })}
                            </ul>
                          </>
                        )}
                        {rj?.outstanding_achievements && (
                          <p className="text-slate-600 dark:text-slate-300">
                            <strong>Thành tích nổi bật:</strong> {rj.outstanding_achievements}
                          </p>
                        )}
                        {rj?.limitations && (
                          <p className="text-slate-600 dark:text-slate-300">
                            <strong>Hạn chế đáng lưu ý:</strong> {rj.limitations}
                          </p>
                        )}
                        {items.length > 0 && (
                          <div className="pt-1">
                            <PrintableEvaluationSheet
                              sheetCode="A1.1"
                              studentName={selected.student_name}
                              studentCode={selected.student_code}
                              topicOrUnit={selected.enterprise_name}
                              evaluatorName={selected.company_evaluation?.evaluator_name}
                              items={items.map((it, idx) => ({
                                criterion_code: it.criterion_code ?? `A11_${idx + 1}`,
                                criterion: it.criterion ?? it.label ?? `Tiêu chí ${idx + 1}`,
                                label: it.label ?? it.criterion ?? `Tiêu chí ${idx + 1}`,
                                max_score: it.max_score,
                                score: it.score,
                                achieved: it.achieved,
                                clo_required: it.clo_required,
                                weight: 0.1,
                                raw_score: Number(it.score ?? (it.achieved ? (it.max_score ?? 1) : 0)),
                              }))}
                              comments={selected.company_evaluation?.evaluator_notes}
                              extraNotes={[
                                { label: 'Thành tích nổi bật', value: rj?.outstanding_achievements },
                                { label: 'Hạn chế đáng lưu ý', value: rj?.limitations },
                              ]}
                            />
                          </div>
                        )}
                      </div>
                    );
                  })()}
                  {(selected.source === 'EXTERNAL' || selected.source === 'PARTNER') &&
                  selected.submission?.status === 'VERIFIED' &&
                  (selected.company_evaluation.status === 'PENDING' ||
                    (selected.source === 'PARTNER' && selected.company_evaluation.status === 'SUBMITTED')) ? <>
                    <FormField label="Điểm trên phiếu đã đối chiếu (0–10)" required><Input aria-label="Điểm trên phiếu đã đối chiếu" type="number" min={0} max={10} step="0.01" value={officialScore} onChange={(e) => setOfficialScore(e.target.value)} /></FormField>
                    <FormField label="Người đánh giá trên phiếu đã xác minh" required><Input aria-label="Người đánh giá trên phiếu đã xác minh" value={evaluatorName} onChange={(e) => setEvaluatorName(e.target.value)} /></FormField>
                    <Button size="sm" disabled={isReadOnly || isOfferingArchivedStatus(selected.offering_status) || !officialScore.trim() || evaluatorName.trim().length < 2 || verifyEvaluationMutation.isPending} onClick={() => setEvaluationDecision({ row: selected, action: 'VERIFIED', score: officialScore, name: evaluatorName.trim() })}>Xác minh phiếu DN</Button>
                    <Button size="sm" variant="outline" disabled={isReadOnly || isOfferingArchivedStatus(selected.offering_status) || verifyEvaluationMutation.isPending} onClick={() => setEvaluationDecision({ row: selected, action: 'CHANGES_REQUESTED', score: '', name: '' })}>Yêu cầu bổ sung phiếu DN</Button>
                  </> : (selected.company_evaluation.status === 'PENDING' || selected.company_evaluation.status === 'SUBMITTED') && <p>Cần xác minh bộ hồ sơ đạt trước khi đối chiếu phiếu và điểm DN.</p>}
                  <p>Xác minh phiếu là nguồn đối chiếu; quyết định điểm TT được ghi riêng bên dưới.</p>
                </>
              ) : (
                <p className="text-slate-500">Chưa có phiếu đánh giá từ doanh nghiệp hoặc sinh viên.</p>
              )}
            </div>
            {!(isReadOnly || isOfferingArchivedStatus(selected.offering_status)) && (
              <InternshipGradeApproval key={selected.id} placement={selected} onApproved={() => setSelected(null)} />
            )}
          </div>
        )}
      </EntityDrawer>

      <ApprovalModal
        open={Boolean(decision)}
        onOpenChange={(o) => !o && setDecision(null)}
        title={decision?.action === 'VERIFIED' ? 'Xác minh bộ hồ sơ thực tập' : 'Yêu cầu sinh viên chỉnh sửa hồ sơ Thực tập'}
        description="Quyết định áp dụng đúng phiên bản đã đọc, không tự xác nhận điểm trên phiếu đánh giá."
        confirmLabel="Gửi quyết định hồ sơ"
        loading={verifySubMutation.isPending}
        onSubmit={(reason) => {
          if (decision) {
            verifySubMutation.mutate({
              submission: decision.submission,
              decision: decision.action,
              reason,
            });
          }
        }}
      />
      <ApprovalModal open={Boolean(evaluationDecision)} onOpenChange={(open) => !open && setEvaluationDecision(null)}
        title={evaluationDecision?.action === 'VERIFIED' ? 'Xác minh điểm trên phiếu DN' : 'Yêu cầu bổ sung phiếu đánh giá DN'}
        description={evaluationDecision ? `${evaluationDecision.row.student_name} · ${evaluationDecision.row.company_evaluation?.signed_file_name}. ${evaluationDecision.action === 'VERIFIED' ? `Điểm đối chiếu: ${evaluationDecision.score}; người đánh giá: ${evaluationDecision.name}.` : 'Bộ hồ sơ sẽ được mở để sinh viên nộp phiên bản bổ sung, giữ nguyên phiếu cũ.'} Ghi căn cứ liên hệ/đối chiếu; không phê duyệt điểm TT hoặc công bố điểm.` : undefined}
        confirmLabel="Gửi quyết định phiếu DN" loading={verifyEvaluationMutation.isPending}
        onSubmit={(reason) => { if (evaluationDecision) verifyEvaluationMutation.mutate({ snapshot: evaluationDecision, reason }); }} />
    </div>
  );
}
