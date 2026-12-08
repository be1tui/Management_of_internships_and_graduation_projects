import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { Button } from '../../components/ui/button';
import { similarityApi, similarityError } from './api';
import { JobStatus, Pager, QueryNotice, ReportPanel } from './ReportPanel';
import { interval, isBusy, useRequestKey, useSimilarityScope } from './state';

export function DraftPanel({ assignmentId }: { assignmentId: string }) {
  const scope = useSimilarityScope();
  const client = useQueryClient();
  const [files, setFiles] = useState<UploadedFileItem[]>([]);
  const [selected, setSelected] = useState('');
  const [page, setPage] = useState(1);
  const request = useRequestKey();
  const history = useQuery({
    queryKey: [...scope, 'prechecks', assignmentId, page],
    queryFn: ({ signal }) => similarityApi.quota(assignmentId, page, signal),
    retry: false, staleTime: 0,
    refetchInterval: (q) => interval(q.state.dataUpdateCount, Boolean(q.state.data?.data.items.some(isBusy)), q.state.status === 'error'),
  });
  const submit = useMutation({
    mutationFn: (fileId: string) => similarityApi.precheck(assignmentId, fileId, request.key(fileId)),
    onSuccess: () => {
      setFiles([]);
      setPage(1);
      request.clear();
      void client.invalidateQueries({ queryKey: [...scope, 'prechecks', assignmentId] });
    },
  });
  const quota = history.data?.data.quota;
  return <section className="space-y-3 rounded-xl border border-slate-200 p-4 dark:border-slate-700" aria-label="Kiểm tra bản nháp">
    <h3 className="text-sm font-semibold">Kiểm tra tương đồng bản nháp</h3>
    <QueryNotice pending={history.isPending} error={history.error} retry={() => void history.refetch()} />
    {!history.isError && quota && <>
      <p className="text-sm text-slate-600 dark:text-slate-300">Còn <strong data-testid="draft-quota">{quota.remaining}/{quota.limit}</strong> lượt · {quota.reserved} đang xử lý</p>
      {quota.remaining > 0 && <div className="max-w-xl space-y-2" data-testid="draft-upload">
        <FileUploadDropzone category="REPORT" label="Tệp bản nháp (PDF/DOCX)" files={files} onChange={setFiles} />
        <Button size="sm" disabled={!files[0]} loading={submit.isPending} onClick={() => files[0] && submit.mutate(files[0].file_id)}>
          Kiểm tra bản nháp
        </Button>
      </div>}
      {submit.isError && <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">{similarityError(submit.error)}</p>}
      {history.data?.data.items.map((job, index) => <article key={job.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
        <div><p className="text-xs text-slate-500">Bản nháp {(history.data?.meta?.total ?? 0) - (page - 1) * 10 - index}</p><JobStatus job={job} /></div>
        {job.report_id && <Button size="sm" variant="outline" onClick={() => setSelected(job.report_id!)}>Xem kết quả bản nháp</Button>}
      </article>)}
      <Pager page={page} total={history.data?.meta?.total} onChange={setPage} />
    </>}
    <EntityDrawer open={Boolean(selected) && !history.isError} onOpenChange={(open) => !open && setSelected('')}
      title="Kết quả kiểm tra bản nháp" subtitle="Chỉ sinh viên sở hữu bản nháp có quyền xem.">
      {selected && <ReportPanel key={selected} id={selected} />}
    </EntityDrawer>
  </section>;
}
