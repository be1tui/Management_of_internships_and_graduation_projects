import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileSearch } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { FormField, Select, Textarea } from '../../components/ui/input';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { formatDateTimeVN } from '../../lib/format';
import { errorCode, similarityApi, similarityError, similarityMessage, type Job, type Match, type Report,
  type ReviewAction, type VersionSummary } from './api';
import { CHECK_SCOPE_LABEL, SOURCE_CATEGORY_LABEL, excerptBounds, interval, isBusy, percentage, statusLabels, useRequestKey, useSimilarityScope } from './state';
import { TurnitinViewer } from './TurnitinViewer';

export function QueryNotice({ pending, error, retry }: { pending: boolean; error: unknown; retry: () => void }) {
  if (pending) return <p role="status" className="text-sm text-slate-500">Đang tải dữ liệu…</p>;
  if (!error) return null;
  const code = errorCode(error);
  return <div className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700" role="alert">
    <p>{similarityError(error)}</p>
    {![ 'NOT_ENABLED', 'POLICY_BLOCKED', 'FORBIDDEN', 'NOT_FOUND' ].includes(code ?? '') && (
      <Button variant="outline" size="sm" className="mt-2" onClick={retry}>Tải lại</Button>
    )}
  </div>;
}

export function Pager({ page, total, size = 10, onChange }: { page: number; total?: number; size?: number; onChange: (page: number) => void }) {
  if (page === 1 && (!total || total <= size)) return null;
  const last = Math.max(1, Math.ceil((total ?? 0) / size));
  return <nav aria-label="Phân trang" className="flex items-center gap-3 text-sm">
    <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => onChange(page - 1)}>Trang trước</Button>
    <span>Trang {page} / {last}</span>
    <Button size="sm" variant="outline" disabled={page >= last} onClick={() => onChange(page + 1)}>Trang sau</Button>
  </nav>;
}

export function JobStatus({ job }: { job: Job }) {
  return <div className="text-sm">
    <span className="font-medium">{statusLabels[job.status]}</span>
    {job.progress && <span className="ml-2 text-slate-500">{statusLabels[job.progress]}</span>}
    {job.error_code && <p className="mt-1 text-rose-700 dark:text-rose-300">{similarityMessage(job.error_code)}</p>}
  </div>;
}

function Highlight({ match }: { match: Match }) {
  if (!match.target_excerpt) return <p className="text-sm text-slate-500">Phiên bản báo cáo này chỉ có vị trí đoạn khớp.</p>;
  const first = match.target_locations[0];
  const length = first ? first[2] - first[1] : Array.from(match.target_excerpt).length;
  const [, matched, trailing] = excerptBounds(match.target_excerpt, 0, length);
  return <p className="whitespace-pre-wrap break-words text-sm leading-relaxed">
    <mark className="rounded bg-amber-100 px-0.5 text-slate-950 dark:bg-amber-300">{matched}</mark>{trailing}
  </p>;
}

const reviewLabels: Record<ReviewAction, string> = {
  STUDENT_EXPLANATION: 'Giải trình của sinh viên',
  ADVISOR_COMMENT: 'Nhận xét của GVHD',
  REVIEWER_COMMENT: 'Nhận xét phản biện',
  FACULTY_CONCLUSION: 'Kết luận của Khoa',
};

function ReviewForm({ report, action }: { report: Report; action: ReviewAction }) {
  const scope = useSimilarityScope();
  const queryClient = useQueryClient();
  const [text, setText] = useState('');
  const request = useRequestKey();
  const review = useMutation({
    mutationFn: (value: string) => similarityApi.review(report.report_id, action, value, request.key(value)),
    onSuccess: () => {
      setText('');
      request.clear();
      void queryClient.invalidateQueries({ queryKey: scope });
    },
  });
  return <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); review.mutate(text.trim()); }}>
    <label className="block text-sm font-medium" htmlFor="similarity-review">{reviewLabels[action]}</label>
    <Textarea id="similarity-review" value={text} maxLength={2000} onChange={(event) => setText(event.target.value)} rows={3} />
    {review.isError && <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">{similarityError(review.error)}</p>}
    {review.isSuccess && <p role="status" className="text-sm text-emerald-700 dark:text-emerald-300">Đã lưu ý kiến</p>}
    <Button type="submit" size="sm" disabled={text.trim().length < 3} loading={review.isPending}>Gửi {reviewLabels[action].toLowerCase()}</Button>
  </form>;
}

function ExportButtons({ id }: { id: string }) {
  const controller = useRef<AbortController | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => () => controller.current?.abort(), []);

  async function download(format: 'pdf' | 'csv') {
    const signal = new AbortController();
    controller.current = signal;
    setBusy(true);
    setError('');
    try {
      const bytes = await similarityApi.export(id, format, signal.signal);
      if (signal.signal.aborted) return;
      const url = URL.createObjectURL(bytes);
      const link = document.createElement('a');
      link.href = url;
      link.download = `datn-similarity.${format}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (cause) {
      if (!signal.signal.aborted) setError(similarityError(cause));
    } finally {
      if (!signal.signal.aborted) setBusy(false);
    }
  }
  return <div className="flex flex-wrap gap-2">
    <Button size="sm" variant="outline" disabled={busy} onClick={() => void download('csv')}><Download className="h-4 w-4" /> Xuất CSV</Button>
    <Button size="sm" variant="outline" disabled={busy} onClick={() => void download('pdf')}><Download className="h-4 w-4" /> Xuất PDF</Button>
    {error && <p role="alert" className="w-full text-sm text-rose-700">{error}</p>}
  </div>;
}

export function ReportPanel({ id, action, exportAllowed = false }: { id: string; action?: ReviewAction; exportAllowed?: boolean }) {
  const scope = useSimilarityScope();
  const [page, setPage] = useState(1);
  const [viewMode, setViewMode] = useState<'overview' | 'viewer'>('overview');
  const reportQuery = useQuery({
    queryKey: [...scope, 'report', id], queryFn: ({ signal }) => similarityApi.report(id, signal),
    staleTime: 0, gcTime: 0, retry: false, refetchOnWindowFocus: true,
  });
  const report = reportQuery.data;
  const matches = useQuery({
    queryKey: [...scope, 'matches', id, page],
    queryFn: ({ signal }) => similarityApi.matches(id, page, signal),
    enabled: Boolean(!reportQuery.isFetching && report && !report.redacted && !reportQuery.isError),
    staleTime: 0, gcTime: 0, retry: false, refetchOnWindowFocus: true,
  });
  if (reportQuery.isPending || reportQuery.isError || !report) {
    return <QueryNotice pending={reportQuery.isPending} error={reportQuery.error} retry={() => void reportQuery.refetch()} />;
  }
  return <section className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="inline-flex rounded-lg border border-slate-200 p-0.5 text-xs dark:border-slate-700" role="tablist" aria-label="Chế độ xem báo cáo">
        <button
          type="button"
          role="tab"
          aria-selected={viewMode === 'overview'}
          onClick={() => setViewMode('overview')}
          className={`rounded-md px-2.5 py-1 font-medium transition ${viewMode === 'overview' ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'}`}
        >
          Tổng quan
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={viewMode === 'viewer'}
          onClick={() => setViewMode('viewer')}
          className={`rounded-md px-2.5 py-1 font-medium transition ${viewMode === 'viewer' ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'}`}
        >
          Xem 2 cột (Turnitin)
        </button>
      </div>
      {report.report_hash && !report.redacted && (
        <span
          className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300"
          title={`SHA-256: ${report.report_hash}`}
          data-testid="report-hash"
        >
          SHA-256: {report.report_hash.slice(0, 12)}…
        </span>
      )}
    </div>
    {viewMode === 'viewer' ? (
      <>
        {exportAllowed && <ExportButtons id={id} />}
        <TurnitinViewer report={report} />
      </>
    ) : (
      <>
    <div className="grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-4 dark:bg-slate-800">
      <div>
        <p className="text-xs text-slate-500 dark:text-slate-300">Tỷ lệ tương đồng văn bản</p>
        <p className="pt-1 text-2xl font-semibold text-indigo-700 dark:text-indigo-300" data-testid="lexical-percent">{percentage(report.lexical_percent)}</p>
      </div>
      <div className="text-sm">
        <p>{statusLabels[report.lexical_status]}</p>
        <p>{statusLabels[report.freshness]}</p>
        {report.version_id && <p>{statusLabels[report.review_state]}</p>}
      </div>
    </div>
    {report.semantic_only_percent != null && report.semantic_only_percent > 0 && (
      <p className="text-sm text-amber-800 dark:text-amber-200">
        Tương đồng ngữ nghĩa bổ sung (nghi vấn diễn đạt lại): <strong>{percentage(report.semantic_only_percent)}</strong>
      </p>
    )}
    {!report.redacted && report.source_breakdown && (
      <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-200 bg-white p-3 text-xs sm:grid-cols-4 dark:border-slate-700 dark:bg-slate-900">
        <div>
          <span className="text-slate-500">Nội bộ</span>
          <p className="font-semibold text-slate-900 dark:text-slate-100">
            {report.source_breakdown.internal_percent == null ? '—' : percentage(report.source_breakdown.internal_percent)}
          </p>
        </div>
        <div>
          <span className="text-slate-500">Học thuật</span>
          <p className="font-semibold text-slate-900 dark:text-slate-100">
            {report.source_breakdown.academic_percent == null ? '—' : percentage(report.source_breakdown.academic_percent)}
          </p>
        </div>
        <div>
          <span className="text-slate-500">Internet</span>
          <p className="font-semibold text-slate-900 dark:text-slate-100">
            {report.source_breakdown.internet_percent == null ? '—' : percentage(report.source_breakdown.internet_percent)}
          </p>
        </div>
        <div>
          <span className="text-slate-500">Tổng hợp (Union)</span>
          <p className="font-semibold text-indigo-700 dark:text-indigo-300">
            {report.source_breakdown.overall_percent == null ? '—' : percentage(report.source_breakdown.overall_percent)}
          </p>
        </div>
      </div>
    )}
    {report.explanation_summary && (
      <div className="rounded-lg border border-indigo-200 bg-indigo-50/70 p-3 text-sm text-indigo-950 dark:border-indigo-900 dark:bg-indigo-950/40 dark:text-indigo-100">
        {report.explanation_source === 'LLM' && (
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">
            Phân tích minh chứng AI{report.explanation_provider ? ` (${report.explanation_provider})` : ''}
          </p>
        )}
        <p>{report.explanation_summary}</p>
      </div>
    )}
    <p className="text-sm text-slate-600 dark:text-slate-300">{report.disclaimer}</p>
    <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
      <div><dt className="text-slate-500">Thời điểm đối chiếu</dt><dd>{formatDateTimeVN(report.snapshot_at)}</dd></div>
      {!report.redacted && <>
        <div>
          <dt className="text-slate-500">Phạm vi đối chiếu</dt>
          <dd>{CHECK_SCOPE_LABEL[report.check_scope ?? 'INTERNAL']} · {report.check_scope === 'EXTERNAL' ? 'OpenAlex, Crossref, arXiv & Internet' : 'Cùng đợt học phần và kho lịch sử của Khoa'}</dd>
        </div>
        <div><dt className="text-slate-500">Nguồn trong kho được phép</dt><dd>{report.eligible_sources ?? '—'} đã lập chỉ mục · {report.pending_sources ?? '—'} đang chờ · {report.failed_sources ?? '—'} lỗi</dd></div>
        <div><dt className="text-slate-500">Văn bản đối chiếu</dt><dd>{report.matched_tokens ?? '—'} / {report.eligible_tokens ?? '—'} token · {report.excluded_tokens ?? '—'} loại trừ</dd></div>
        {report.coverage.total_pages != null && <div><dt className="text-slate-500">Trang đọc được</dt><dd>{report.coverage.extracted_pages} / {report.coverage.total_pages}</dd></div>}
        {report.coverage.observed_blocks != null && <div><dt className="text-slate-500">Khối đọc được</dt><dd>{report.coverage.extracted_blocks} / {report.coverage.observed_blocks}</dd></div>}
      </>}
    </dl>
    {report.warnings.length > 0 && <ul className="space-y-1 rounded-lg bg-amber-50 p-3 text-sm text-amber-950 dark:bg-amber-950/50 dark:text-amber-100">
      {[...new Set(report.warnings.map((code) => similarityMessage(code, 'Có giới hạn trích xuất cần xem lại.')))].map((message) => <li key={message}>{message}</li>)}
    </ul>}
    {exportAllowed && <ExportButtons id={id} />}
    {!report.redacted && <div className="space-y-2">
      <h3 className="text-sm font-semibold">Đoạn trùng và nguồn ẩn danh</h3>
      <QueryNotice pending={reportQuery.isFetching || matches.isFetching || matches.isPending} error={matches.error} retry={() => void matches.refetch()} />
      {!reportQuery.isFetching && !matches.isFetching && !matches.isError && matches.data?.data.length === 0 && <p className="text-sm text-slate-500">Chưa có đoạn trùng hiển thị.</p>}
      {!reportQuery.isFetching && !matches.isFetching && !matches.isError && matches.data?.data.map((m) => <article key={m.id} className="space-y-2 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
          <span>
            {m.source_category && m.source_category !== 'INTERNAL'
              ? `${SOURCE_CATEGORY_LABEL[m.source_category]} (${m.source_domain ?? m.source_provider ?? m.source_label})`
              : m.source_label.replace(/^Nguon-/, 'Nguồn ')}
            {' · '}
            {m.type === 'EXACT' ? 'Trùng nguyên văn' : m.type === 'NEAR_EXACT' ? 'Gần trùng' : 'Gần về ngữ nghĩa'}
          </span>
          {m.ai_classification && (
            <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[11px] font-medium text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200">
              {m.ai_classification}
            </span>
          )}
        </div>
        {m.source_category && m.source_category !== 'INTERNAL' && (m.source_title || m.source_url) && (
          <div className="space-y-1 text-xs text-slate-600 dark:text-slate-300">
            {m.source_title && <p className="break-words font-medium">{m.source_title}</p>}
            {m.source_url && (
              <p className="break-all">
                <a href={m.source_url} target="_blank" rel="noreferrer noopener" className="text-indigo-700 underline dark:text-indigo-300">
                  {m.source_doi ? `DOI: ${m.source_doi}` : m.source_url}
                </a>
              </p>
            )}
          </div>
        )}
        <Highlight match={m} />
        {m.source_category && m.source_category !== 'INTERNAL' && m.public_source_excerpt && (
          <p className="rounded bg-emerald-50/70 p-2 text-xs text-emerald-950 dark:bg-emerald-950/30 dark:text-emerald-100">
            <span className="font-semibold">Nguồn công khai: </span>{m.public_source_excerpt}
          </p>
        )}
        {m.ai_explanation && (
          <p className="rounded bg-slate-50 p-2 text-xs text-slate-700 dark:bg-slate-800/80 dark:text-slate-200">
            {m.ai_explanation}
          </p>
        )}
        <p className="text-xs text-slate-500">Vị trí token {m.target_token_span[0] + 1}–{m.target_token_span[1]}</p>
      </article>)}
      <Pager page={page} total={matches.data?.meta?.total} onChange={setPage} />
    </div>}
    {Boolean(report.reviews?.length) && <ul className="space-y-2" aria-label="Ý kiến trên báo cáo">
      {report.reviews?.map((review) => <li key={review.id} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700">
        <strong>{reviewLabels[review.action_type]}</strong>
        <p className="whitespace-pre-wrap break-words">{review.content}</p>
      </li>)}
    </ul>}
    {action && report.version_id && !report.redacted && <ReviewForm report={report} action={action} />}
      </>
    )}
  </section>;
}

export function VersionPanel({ versionId, action, facultyControls }: {
  versionId: string; action?: ReviewAction; facultyControls?: (summary: VersionSummary) => ReactNode;
}) {
  const scope = useSimilarityScope();
  const [, userId, role, sessionRevision, authzVersion] = scope;
  const queryClient = useQueryClient();
  const [picked, setPicked] = useState('');
  const [page, setPage] = useState(1);
  const summary = useQuery({
    queryKey: [...scope, 'version', versionId], queryFn: ({ signal }) => similarityApi.version(versionId, signal),
    staleTime: 0, retry: false,
    refetchInterval: (query) => interval(query.state.dataUpdateCount, isBusy(query.state.data?.latest_attempt), query.state.status === 'error'),
  });
  const attempt = summary.data?.latest_attempt;
  const history = useQuery({
    queryKey: [...scope, 'history', versionId, page], queryFn: ({ signal }) => similarityApi.history(versionId, page, signal),
    enabled: Boolean(summary.data && !summary.isError), staleTime: 0, retry: false,
  });
  useEffect(() => {
    if (attempt && !isBusy(attempt)) void queryClient.invalidateQueries({
      queryKey: ['similarity', userId, role, sessionRevision, authzVersion, 'history', versionId],
    });
  }, [attempt?.id, attempt?.status, queryClient, userId, role, sessionRevision, authzVersion, versionId]);

  if (summary.isPending || summary.isError || !summary.data) {
    return <QueryNotice pending={summary.isPending} error={summary.error} retry={() => void summary.refetch()} />;
  }
  const usable = summary.data.latest_usable_report;
  const selected = picked || usable?.report_id || history.data?.data[0]?.report_id;
  return <div className="space-y-4">
    {attempt ? <JobStatus job={attempt} /> : <p className="text-sm text-slate-500">{statusLabels[summary.data.state ?? 'NOT_RUN']}</p>}
    {attempt && usable && attempt.generation !== usable.generation && <p className="text-sm text-slate-500">
      Đang hiển thị báo cáo dùng được từ lần kiểm tra {usable.generation}.
    </p>}
    {summary.data.concluded_report && summary.data.concluded_report.report_id !== selected && <p className="text-sm text-slate-500">
      Kết luận hiện có gắn với lần kiểm tra {summary.data.concluded_report.generation}.
    </p>}
    {facultyControls?.(summary.data)}
    {history.isError && <QueryNotice pending={false} error={history.error} retry={() => void history.refetch()} />}
    {Boolean(history.data?.data.length) && <FormField label="Lịch sử kiểm tra">
      <Select aria-label="Lịch sử kiểm tra" value={picked} onChange={(event) => setPicked(event.target.value)}>
        <option value="">Mới nhất có thể xem</option>
        {history.data?.data.map((item) => <option key={item.report_id} value={item.report_id}>Lần {item.generation} · {statusLabels[item.lexical_status]}</option>)}
      </Select>
    </FormField>}
    <Pager page={page} total={history.data?.meta?.total} onChange={(value) => { setPage(value); setPicked(''); }} />
    {selected && <ReportPanel key={selected} id={selected} action={action} exportAllowed={Boolean(facultyControls)} />}
  </div>;
}

export function SimilarityButton({ versionId, title, action }: { versionId: string; title: string; action: ReviewAction }) {
  const [open, setOpen] = useState(false);
  return <>
    <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
      <FileSearch className="h-4 w-4" /> Xem báo cáo tương đồng
    </Button>
    <EntityDrawer open={open} onOpenChange={setOpen} title="Báo cáo kiểm tra tương đồng" subtitle={title} widthClass="max-w-2xl lg:max-w-5xl">
      {open && <VersionPanel key={versionId} versionId={versionId} action={action} />}
    </EntityDrawer>
  </>;
}
