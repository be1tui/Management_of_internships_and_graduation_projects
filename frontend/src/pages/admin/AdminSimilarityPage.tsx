import { useQuery } from '@tanstack/react-query';
import { PageHeader } from '../../components/common/PageHeader';
import { similarityApi } from '../../features/similarity/api';
import { QueryNotice } from '../../features/similarity/ReportPanel';
import { statusLabels, useSimilarityScope } from '../../features/similarity/state';
import { FailedJobs } from '../faculty/FacultySimilarityPage';

export function AdminSimilarityPage() {
  const scope = useSimilarityScope();
  const operations = useQuery({
    queryKey: [...scope, 'operations'],
    queryFn: ({ signal }) => similarityApi.operations(signal),
  });
  return <div className="space-y-4">
    <PageHeader title="Vận hành kiểm tra tương đồng" />
    <QueryNotice pending={operations.isPending} error={operations.error} retry={() => void operations.refetch()} />
    {operations.data && <>
      <dl className="flex flex-wrap gap-4 text-sm">
        <div><dt>Worker hoạt động</dt><dd>{operations.data.active_workers}</dd></div>
        {Object.entries(operations.data.queue).map(([status, count]) => <div key={status}><dt>{statusLabels[status]}</dt><dd>{count}</dd></div>)}
      </dl>
      <FailedJobs />
    </>}
  </div>;
}
