import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { PageHeader } from '../../components/common/PageHeader';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';
import { useToast } from '../../hooks/use-toast';
import { formatDateTimeVN } from '../../lib/format';
import { similarityApi, similarityError, similarityMessage, type CheckScope, type FacultySubmission, type Offering, type VersionSummary } from '../../features/similarity/api';
import { JobStatus, Pager, QueryNotice, VersionPanel } from '../../features/similarity/ReportPanel';
import { VersionComparePanel } from '../../features/similarity/VersionComparePanel';
import { CHECK_SCOPE_LABEL, isBusy, interval, statusLabels, useRequestKey, useSimilarityScope } from '../../features/similarity/state';

const reportStates = ['NOT_RUN', 'QUEUED', 'RUNNING', 'SUCCEEDED', 'PARTIAL', 'STALE', 'FAILED', 'CANCELLED'];
const indexStates = ['PENDING', 'INDEXING', 'READY', 'PARTIAL', 'FAILED', 'REVOKED'];

function Filter({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (next: string) => void }) {
  return <FormField label={label}>
    <Select aria-label={label} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">Tất cả</option>
      {options.map((item) => <option key={item} value={item}>{statusLabels[item]}</option>)}
    </Select>
  </FormField>;
}

function VerifyControls({ submission, summary }: { submission: FacultySubmission; summary: VersionSummary }) {
  const scope = useSimilarityScope();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [decision, setDecision] = useState<'VERIFIED' | 'CHANGES_REQUESTED' | null>(null);
  const latest = summary.latest_usable_report;
  const canVerify = !summary.verify_requires_review ||
    Boolean(latest?.freshness === 'FRESH' && latest.review_state === 'REVIEWED'
      && latest.lexical_status === 'SUCCEEDED' && latest.generation === summary.latest_attempt?.generation);
  const verify = useMutation({
    mutationFn: ({ action, reason }: { action: 'VERIFIED' | 'CHANGES_REQUESTED'; reason: string }) =>
      similarityApi.verify(submission.submission_id, action, reason, latest ?? undefined),
    onSuccess: () => {
      setDecision(null);
      toast({ title: 'Đã lưu quyết định hồ sơ', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: scope });
      void queryClient.invalidateQueries({ queryKey: ['thesis-submission'] });
    },
    onError: (error) => toast({ title: similarityError(error), variant: 'error' }),
  });
  if (!submission.is_current || submission.submission_status !== 'SUBMITTED') return null;
  return <>
    <div className="flex flex-wrap gap-2">
      <Button size="sm" disabled={!canVerify} onClick={() => setDecision('VERIFIED')}>Xác minh hồ sơ</Button>
      <Button size="sm" variant="outline" onClick={() => setDecision('CHANGES_REQUESTED')}>Yêu cầu chỉnh sửa</Button>
    </div>
    {!canVerify && <p className="text-sm text-slate-500">{similarityMessage('AI_REVIEW_REQUIRED')}</p>}
    <ApprovalModal open={decision !== null} onOpenChange={(open) => !open && setDecision(null)}
      title={decision === 'CHANGES_REQUESTED' ? 'Yêu cầu chỉnh sửa hồ sơ' : 'Xác minh hồ sơ đồ án'}
      confirmLabel="Lưu quyết định" variant="primary" loading={verify.isPending}
      onSubmit={(reason) => { if (decision) verify.mutate({ action: decision, reason }); }} />
  </>;
}

function FacultyReport({ offering, initial }: { offering: string; initial: FacultySubmission }) {
  const scope = useSimilarityScope();
  const [page, setPage] = useState(1);
  const [chosen, setChosen] = useState(initial);
  const versions = useQuery({
    queryKey: [...scope, 'faculty-versions', offering, initial.assignment_id, page],
    queryFn: ({ signal }) => similarityApi.submissionVersions(offering, initial.assignment_id, page, signal),
    retry: false,
  });
  const rows = versions.data?.data ?? [];
  const selected = rows.find((row) => row.version_id === chosen.version_id) ?? chosen;
  return <div className="space-y-4">
    <QueryNotice pending={versions.isPending} error={versions.error} retry={() => void versions.refetch()} />
    {!versions.isError && versions.data && <>
      <FormField label="Phiên bản bài nộp">
        <Select aria-label="Phiên bản bài nộp" value={selected.version_id} onChange={(event) => {
          const version = rows.find((row) => row.version_id === event.target.value);
          if (version) setChosen(version);
        }}>
          {!rows.some((row) => row.version_id === selected.version_id) && (
            <option value={selected.version_id}>Phiên bản {selected.revision_no}</option>
          )}
          {rows.map((row) => <option key={row.version_id} value={row.version_id}>Phiên bản {row.revision_no}</option>)}
        </Select>
      </FormField>
      <Pager page={page} total={versions.data.meta?.total} onChange={setPage} />
      {rows.length >= 2 && (
        <VersionComparePanel
          currentVersionId={selected.version_id}
          versions={rows.map((row) => ({ version_id: row.version_id, revision_no: row.revision_no }))}
        />
      )}
      <VersionPanel key={selected.version_id} versionId={selected.version_id} action="FACULTY_CONCLUSION"
        facultyControls={(summary) => <VerifyControls submission={selected} summary={summary} />} />
    </>}
  </div>;
}

function Submissions({ offering }: { offering: Offering }) {
  const scope = useSimilarityScope();
  const queryClient = useQueryClient();
  const request = useRequestKey();
  const { toast } = useToast();
  const [state, setState] = useState('');
  const [checkScope, setCheckScope] = useState<CheckScope>('INTERNAL');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string[]>([]);
  const [open, setOpen] = useState<FacultySubmission | null>(null);
  const [task, setTask] = useState<'recheck' | 'reconcile' | null>(null);
  const [outcome, setOutcome] = useState<{ count: number; failures: string[]; more?: boolean; failed?: number; revision?: { active: number; historical: number } } | null>(null);
  const rows = useQuery({
    queryKey: [...scope, 'faculty-submissions', offering.id, state, page],
    queryFn: ({ signal }) => similarityApi.submissions(offering.id, state, page, signal),
    staleTime: 0, retry: false,
    refetchInterval: (query) => interval(query.state.dataUpdateCount,
      Boolean(query.state.data?.data.some((row) => row.state === 'QUEUED' || row.state === 'RUNNING')),
      query.state.status === 'error'),
  });
  const mutate = useMutation({
    mutationFn: ({ kind, reason }: { kind: 'recheck' | 'reconcile'; reason: string }) => kind === 'recheck'
      ? similarityApi.recheck(selected, reason, request.key({ kind, reason, selected, checkScope }), checkScope)
      : similarityApi.reconcile(offering.id, reason, request.key({ kind, reason, offering: offering.id, checkScope }), checkScope),
    onSuccess: (result) => {
      setOutcome({
        count: result.items.filter((item) => item.job_id).length,
        failures: result.items.flatMap((item) => item.code ? [similarityMessage(item.code)] : []),
        more: result.has_more,
        failed: result.failed,
        revision: result.revision,
      });
      request.clear();
      setTask(null);
      setSelected([]);
      void queryClient.invalidateQueries({ queryKey: scope });
    },
    onError: (error) => toast({ title: similarityError(error), variant: 'error' }),
  });
  return <Card>
    <CardHeader><h2 className="text-base font-semibold">Bài nộp và trạng thái kiểm tra</h2></CardHeader>
    <CardContent className="space-y-4">
      {offering.thesis_submission_deadline && <p className="text-sm text-slate-500">
        Hạn nộp báo cáo {formatDateTimeVN(offering.thesis_submission_deadline)}
      </p>}
      <div className="flex flex-wrap items-end gap-3">
        <Filter label="Trạng thái báo cáo" value={state} options={reportStates} onChange={(next) => { setState(next); setPage(1); }} />
        <FormField label="Phạm vi kiểm tra lại">
          <Select aria-label="Phạm vi kiểm tra lại" value={checkScope} onChange={(event) => setCheckScope(event.target.value as CheckScope)}>
            {(Object.keys(CHECK_SCOPE_LABEL) as CheckScope[]).map((scopeKey) => (
              <option key={scopeKey} value={scopeKey}>{CHECK_SCOPE_LABEL[scopeKey]}</option>
            ))}
          </Select>
        </FormField>
        <Button variant="outline" disabled={!selected.length} onClick={() => setTask('recheck')}>Kiểm tra lại ({selected.length})</Button>
        <Button variant="outline" onClick={() => setTask('reconcile')}>Đối soát cuối đợt</Button>
      </div>
      {outcome && <div className="rounded-lg bg-slate-50 p-3 text-sm dark:bg-slate-800" role="status">
        <p>Đã đưa {outcome.count} phiên bản vào hàng đợi.</p>
        {outcome.failures.length > 0 && <ul>{outcome.failures.map((message, index) => <li key={index}>{message}</li>)}</ul>}
        {outcome.more && <p>Còn phiên bản chưa được đưa vào hàng đợi. Hãy chạy lượt đối soát tiếp theo.</p>}
        {Boolean(outcome.failed) && <p>Kho có {outcome.failed} nguồn lập chỉ mục lỗi.</p>}
        {outcome.revision && <p>Phiên bản kho của đợt {outcome.revision.active} · Kho lịch sử {outcome.revision.historical}</p>}
      </div>}
      <QueryNotice pending={rows.isPending} error={rows.error} retry={() => void rows.refetch()} />
      {!rows.isError && rows.data?.data.length === 0 && <p className="text-sm text-slate-500">Chưa có bài nộp trong phạm vi đã chọn.</p>}
      {!rows.isError && rows.data?.data.map((row) => <article key={row.version_id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
        <div className="min-w-0 grow">
          <p className="break-words text-sm font-semibold">{row.student_name} · {row.student_code}</p>
          <p className="break-words text-xs text-slate-500">{row.topic_title} · v{row.revision_no} · {statusLabels[row.state]}</p>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={selected.includes(row.version_id)}
            aria-label={`Chọn phiên bản ${row.revision_no} của ${row.student_name}`}
            disabled={selected.length >= 50 && !selected.includes(row.version_id)}
            onChange={(event) => setSelected((ids) => event.target.checked ? [...ids, row.version_id] : ids.filter((id) => id !== row.version_id))} />
          Chọn
        </label>
        <Button variant="outline" size="sm" onClick={() => setOpen(row)}>Xem báo cáo tương đồng</Button>
      </article>)}
      <Pager page={page} total={rows.data?.meta?.total} onChange={setPage} />
      <EntityDrawer open={Boolean(open) && !rows.isError} onOpenChange={(value) => !value && setOpen(null)}
        title="Báo cáo kiểm tra tương đồng" subtitle={open ? `${open.student_name} · phiên bản v${open.revision_no}` : 'Bài nộp đồ án'} widthClass="max-w-2xl lg:max-w-5xl">
        {open && <FacultyReport key={open.version_id} offering={offering.id} initial={open} />}
      </EntityDrawer>
      <ApprovalModal open={Boolean(task)} onOpenChange={(value) => !value && setTask(null)}
        title={task === 'reconcile' ? 'Đối soát sau hạn nộp' : 'Kiểm tra lại các phiên bản đã chọn'}
        confirmLabel="Đưa vào hàng đợi" variant="primary" loading={mutate.isPending}
        onSubmit={(reason) => { if (task) mutate.mutate({ kind: task, reason }); }} />
    </CardContent>
  </Card>;
}

function Corpus({ offering }: { offering: Offering }) {
  const scope = useSimilarityScope();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const [file, setFile] = useState<UploadedFileItem[]>([]);
  const [proof, setProof] = useState('SEED_KHOA_2026');
  const [expires, setExpires] = useState('');
  const [batchErrors, setBatchErrors] = useState<string[]>([]);
  const [removed, setRemoved] = useState<string | null>(null);
  const [history, setHistory] = useState(false);
  const sourceOffering = history && offering.can_manage_history ? undefined : offering.id;
  const request = useRequestKey();
  const PROOF_SUGGESTIONS = ['SEED_KHOA_2026', 'OPEN_ACCESS_CNTT', 'KHOA_LUU_TRU', 'TAI_LIEU_MAU'];
  const sources = useQuery({
    queryKey: [...scope, 'corpus', offering.faculty_id, sourceOffering, status, search, page],
    queryFn: ({ signal }) => similarityApi.corpus(offering.faculty_id, sourceOffering, status, page, signal, search),
    staleTime: 0, retry: false,
    refetchInterval: (query) => interval(query.state.dataUpdateCount,
      Boolean(query.state.data?.data.some((item) => item.index_status === 'PENDING' || item.index_status === 'INDEXING')),
      query.state.status === 'error'),
  });
  function refresh() {
    request.clear();
    void queryClient.invalidateQueries({ queryKey: scope });
  }
  const add = useMutation({
    mutationFn: async () => {
      const failed: UploadedFileItem[] = [];
      const errors: string[] = [];
      let succeeded = 0;
      for (const item of file) {
        const payload = {
          file_id: item.file_id,
          offering_id: sourceOffering,
          faculty_id: offering.faculty_id,
          evidence_ref: proof.trim(),
          ...(expires ? { expires_at: new Date(expires).toISOString() } : {}),
        };
        try {
          await similarityApi.seed(payload, request.key(payload));
          succeeded += 1;
        } catch (err) {
          failed.push(item);
          errors.push(`${item.name}: ${similarityError(err)}`);
        }
      }
      return { total: file.length, succeeded, failed, errors };
    },
    onSuccess: (summary) => {
      setFile(summary.failed);
      setBatchErrors(summary.errors);
      if (summary.succeeded > 0) {
        toast({
          title: `Đã đưa ${summary.succeeded}/${summary.total} tài liệu vào hàng đợi lập chỉ mục`,
          variant: summary.failed.length > 0 ? 'warning' : 'success',
        });
        refresh();
      }
      if (summary.failed.length > 0 && summary.succeeded === 0) {
        toast({ title: summary.errors[0] || 'Không thể nạp tài liệu vào kho', variant: 'error' });
      }
    },
    onError: (error) => toast({ title: similarityError(error), variant: 'error' }),
  });
  const revoke = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => similarityApi.revoke(id, reason, request.key({ id, reason })),
    onSuccess: () => { setRemoved(null); refresh(); },
    onError: (error) => toast({ title: similarityError(error), variant: 'error' }),
  });
  return <Card>
    <CardHeader><h2 className="text-base font-semibold">Kho nguồn đối chiếu</h2></CardHeader>
    <CardContent className="space-y-4">
      {offering.can_manage_history && <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={history} onChange={(event) => {
          setHistory(event.target.checked);
          setPage(1);
          setFile([]);
          setBatchErrors([]);
          setExpires('');
          add.reset();
        }} disabled={add.isPending || revoke.isPending} />
        Quản lý kho lịch sử của Khoa
      </label>}
      <QueryNotice pending={sources.isPending} error={sources.error} retry={() => void sources.refetch()} />
      {!sources.isError && sources.data && <>
        <form className="space-y-3 rounded-lg border border-slate-200 p-4 dark:border-slate-700" onSubmit={(event) => { event.preventDefault(); setBatchErrors([]); add.mutate(); }}>
          <FileUploadDropzone category="REPORT" multiple label="Tệp nguồn đối chiếu (PDF/DOCX — chọn 1 hoặc nhiều file)" files={file} onChange={setFile} helperText="Có thể chọn 1 file hoặc giữ Ctrl/Shift để chọn nhiều file báo cáo cùng lúc." />
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Mã căn cứ xử lý QA" hint="Chữ IN HOA, số, dấu _ . - (tự điền sẵn hoặc chọn nhanh bên dưới)">
              <Input aria-label="Mã căn cứ xử lý QA" value={proof} onChange={(e) => setProof(e.target.value)} maxLength={120} />
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {PROOF_SUGGESTIONS.map((tag) => (
                  <button
                    key={tag}
                    type="button"
                    onClick={() => setProof(tag)}
                    className={`rounded px-2 py-0.5 text-[11px] font-medium border transition-colors ${
                      proof === tag
                        ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300'
                        : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                  >
                    {tag}
                  </button>
                ))}
              </div>
            </FormField>
            <FormField label="Thời điểm hết hạn (tùy chọn)" hint="Để trống để lưu trữ lâu dài (mặc định 10 năm).">
              <Input aria-label="Thời điểm hết hạn" type="datetime-local" value={expires} onChange={(e) => setExpires(e.target.value)} />
            </FormField>
          </div>
          {add.isError && <p role="alert" className="text-sm text-rose-700">{similarityError(add.error)}</p>}
          {batchErrors.length > 0 && (
            <div role="alert" className="space-y-1 rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
              {batchErrors.map((msg) => <p key={msg}>{msg}</p>)}
            </div>
          )}
          <Button type="submit" size="sm" disabled={file.length === 0 || !/^[A-Z0-9_.-]{3,120}$/.test(proof.trim())} loading={add.isPending}>
            {file.length > 1 ? `Đưa ${file.length} nguồn vào hàng đợi` : 'Đưa nguồn vào hàng đợi'}
          </Button>
        </form>
        <div className="grid gap-3 sm:grid-cols-2">
          <Filter label="Trạng thái nguồn" value={status} options={indexStates} onChange={(value) => { setStatus(value); setPage(1); }} />
          <FormField label="Tìm nguồn đối chiếu">
            <Input
              aria-label="Tìm nguồn đối chiếu"
              placeholder="Tên file hoặc mã căn cứ..."
              value={search}
              onChange={(event) => { setSearch(event.target.value); setPage(1); }}
            />
          </FormField>
        </div>
        {sources.data.data.length === 0 && <p className="text-sm text-slate-500">Chưa có nguồn trong bộ lọc.</p>}
        {sources.data.data.map((item) => <article key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3 text-sm dark:bg-slate-800">
          <div className="min-w-0 flex-1 space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-medium truncate">{item.original_name || (item.source_type === 'CORPUS_SEED' ? 'Nguồn do Khoa nạp' : 'Phiên bản bài nộp')}</p>
              <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[11px] font-medium text-slate-700 dark:bg-slate-700 dark:text-slate-200">{statusLabels[item.index_status]}</span>
              {item.evidence_ref && <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[11px] font-medium text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200">{item.evidence_ref}</span>}
            </div>
            <p className="break-all text-xs text-slate-500">{item.source_type === 'CORPUS_SEED' ? 'Nguồn do Khoa nạp' : 'Phiên bản bài nộp'} · {item.id} · Hết hạn {formatDateTimeVN(item.expires_at)}</p>
          </div>
          {item.index_status !== 'REVOKED' && <Button size="sm" variant="danger" onClick={() => setRemoved(item.id)}>Thu hồi nguồn</Button>}
        </article>)}
        <Pager page={page} total={sources.data.meta?.total} onChange={setPage} />
      </>}
      <ApprovalModal open={Boolean(removed)} onOpenChange={(open) => !open && setRemoved(null)}
        title="Thu hồi nguồn đối chiếu" description="Báo cáo và bản xuất sẽ ẩn bằng chứng liên quan đến nguồn này."
        confirmLabel="Thu hồi" loading={revoke.isPending} onSubmit={(reason) => { if (removed) revoke.mutate({ id: removed, reason }); }} />
    </CardContent>
  </Card>;
}

export function FailedJobs({ offering }: { offering?: string }) {
  const scope = useSimilarityScope();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [page, setPage] = useState(1);
  const [chosen, setChosen] = useState<string | null>(null);
  const [retryAllOpen, setRetryAllOpen] = useState(false);
  const request = useRequestKey();
  const jobs = useQuery({ queryKey: [...scope, 'failed', offering, page],
    queryFn: ({ signal }) => similarityApi.failed(page, signal, offering), staleTime: 0, retry: false });
  const retry = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => similarityApi.retry(id, reason, request.key({ id, reason })),
    onSuccess: () => { setChosen(null); request.clear(); void queryClient.invalidateQueries({ queryKey: scope }); },
    onError: (error) => toast({ title: similarityError(error), variant: 'error' }),
  });
  const retryAll = useMutation({
    mutationFn: async (reason: string) => {
      const list = jobs.data?.data ?? [];
      let succeeded = 0;
      let failed = 0;
      for (const job of list) {
        if (isBusy(job)) continue;
        try {
          await similarityApi.retry(job.id, reason, crypto.randomUUID());
          succeeded += 1;
        } catch {
          failed += 1;
        }
      }
      return { succeeded, failed };
    },
    onSuccess: (res) => {
      setRetryAllOpen(false);
      toast({
        title: `Đã đưa ${res.succeeded} tác vụ vào hàng đợi${res.failed > 0 ? ` (${res.failed} tác vụ không đủ điều kiện thử lại)` : ''}`,
        variant: res.succeeded > 0 ? 'success' : 'warning',
      });
      void queryClient.invalidateQueries({ queryKey: scope });
    },
    onError: (error) => toast({ title: similarityError(error), variant: 'error' }),
  });
  const failedList = jobs.data?.data ?? [];
  return <Card><CardHeader className="flex flex-row items-center justify-between gap-2"><h2 className="text-base font-semibold">Tác vụ xử lý lỗi</h2>
      {failedList.length > 1 && (
        <Button size="sm" variant="outline" disabled={retry.isPending || retryAll.isPending} onClick={() => setRetryAllOpen(true)}>
          Thử lại tất cả ({failedList.length})
        </Button>
      )}
    </CardHeader>
    <CardContent className="space-y-3">
      <QueryNotice pending={jobs.isPending} error={jobs.error} retry={() => void jobs.refetch()} />
      {!jobs.isError && failedList.length === 0 && <p className="text-sm text-slate-500">Hiện không có tác vụ lỗi.</p>}
      {!jobs.isError && failedList.map((job) => <div key={job.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
        <div className="min-w-0 flex-1">
          {job.original_name && <p className="truncate text-sm font-medium">{job.original_name}</p>}
          <JobStatus job={job} />
          <p className="break-all text-xs text-slate-500">{job.id} · {job.attempts} lần nhận</p>
        </div>
        <Button size="sm" variant="outline" disabled={isBusy(job) || retryAll.isPending} onClick={() => setChosen(job.id)}>Thử xử lý lại</Button>
      </div>)}
      <Pager page={page} total={jobs.data?.meta?.total} onChange={setPage} />
      <ApprovalModal open={Boolean(chosen)} onOpenChange={(open) => !open && setChosen(null)}
        title="Thử xử lý lại tác vụ" confirmLabel="Đưa vào hàng đợi" variant="primary"
        loading={retry.isPending} onSubmit={(reason) => { if (chosen) retry.mutate({ id: chosen, reason }); }} />
      <ApprovalModal open={retryAllOpen} onOpenChange={setRetryAllOpen}
        title={`Thử xử lý lại ${failedList.length} tác vụ lỗi`} confirmLabel="Đưa tất cả vào hàng đợi" variant="primary"
        loading={retryAll.isPending} onSubmit={(reason) => retryAll.mutate(reason)} />
    </CardContent>
  </Card>;
}

export function FacultySimilarityPage() {
  const scope = useSimilarityScope();
  const [choice, setChoice] = useState('');
  const [page, setPage] = useState(1);
  const [view, setView] = useState<'submissions' | 'corpus' | 'jobs'>('submissions');
  const offerings = useQuery({ queryKey: [...scope, 'offerings', page],
    queryFn: ({ signal }) => similarityApi.offerings(page, signal), staleTime: 0, retry: false });
  const offering = offerings.data?.data.find((item) => item.id === choice) ?? offerings.data?.data[0];
  return <div className="space-y-5">
    <PageHeader title="Kiểm tra tương đồng đồ án" description="Theo dõi bài nộp, kho nguồn và quyết định xác minh theo từng đợt." />
    <QueryNotice pending={offerings.isPending} error={offerings.error} retry={() => void offerings.refetch()} />
    {!offerings.isError && offerings.data?.data.length === 0 && <p className="text-sm text-slate-500">Chưa có đợt thuộc phạm vi của Khoa.</p>}
    {!offerings.isError && offering && <>
      <div className="flex flex-wrap items-end gap-3">
        <FormField label="Đợt học phần">
          <Select aria-label="Đợt học phần" value={offering.id} onChange={(event) => setChoice(event.target.value)}>
            {offerings.data?.data.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </Select>
        </FormField>
        <Pager page={page} total={offerings.data?.meta?.total} size={40} onChange={(value) => { setPage(value); setChoice(''); }} />
      </div>
      <div className="flex flex-wrap gap-2" aria-label="Nghiệp vụ kiểm tra tương đồng">
        <Button variant={view === 'submissions' ? 'primary' : 'outline'} aria-pressed={view === 'submissions'} onClick={() => setView('submissions')}>Bài nộp</Button>
        <Button variant={view === 'corpus' ? 'primary' : 'outline'} aria-pressed={view === 'corpus'} onClick={() => setView('corpus')}>Kho đối chiếu</Button>
        <Button variant={view === 'jobs' ? 'primary' : 'outline'} aria-pressed={view === 'jobs'} onClick={() => setView('jobs')}>Tác vụ lỗi</Button>
      </div>
      {view === 'submissions' && <Submissions key={offering.id} offering={offering} />}
      {view === 'corpus' && <Corpus key={offering.id} offering={offering} />}
      {view === 'jobs' && <FailedJobs key={offering.id} offering={offering.id} />}
    </>}
  </div>;
}
