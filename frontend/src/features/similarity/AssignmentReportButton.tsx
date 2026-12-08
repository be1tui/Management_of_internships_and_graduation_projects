import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button } from '../../components/ui/button';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { FormField, Select } from '../../components/ui/input';
import { thesesApi } from '../theses/api';
import { QueryNotice, VersionPanel } from './ReportPanel';
import { useSimilarityScope } from './state';

export function AssignmentReportButton({ assignmentId, title }: { assignmentId: string; title: string }) {
  const scope = useSimilarityScope();
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState('');
  const submission = useQuery({
    queryKey: [...scope, 'advisor-submission', assignmentId],
    queryFn: ({ signal }) => thesesApi.getThesisSubmission(assignmentId, signal),
    enabled: open, staleTime: 0, retry: false,
  });
  const version = selected || submission.data?.current_version_id || '';
  return <>
    <Button size="sm" variant="outline" onClick={() => setOpen(true)}>Xem báo cáo tương đồng</Button>
    <EntityDrawer open={open} onOpenChange={(value) => { setOpen(value); if (!value) setSelected(''); }}
      title="Báo cáo kiểm tra tương đồng" subtitle={title} widthClass="max-w-2xl">
      {open && <div className="space-y-4">
        <QueryNotice pending={submission.isPending} error={submission.error} retry={() => void submission.refetch()} />
        {!submission.isError && !submission.isPending && !version && <p className="text-sm">Sinh viên chưa nộp quyển báo cáo.</p>}
        {!submission.isError && version && <>
          <FormField label="Phiên bản bài nộp">
            <Select aria-label="Phiên bản bài nộp" value={version} onChange={(event) => setSelected(event.target.value)}>
              {submission.data?.versions.map((item) => <option key={item.id} value={item.id}>Phiên bản {item.revision_no}</option>)}
            </Select>
          </FormField>
          <VersionPanel key={version} versionId={version} action="ADVISOR_COMMENT" />
        </>}
      </div>}
    </EntityDrawer>
  </>;
}
