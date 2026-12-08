import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { PageHeader } from '../../components/common/PageHeader';
import { Button } from '../../components/ui/button';
import { gradesApi } from '../grades/api';
import { thesesApi } from '../theses/api';
import type { DefenseSchedule } from '../../types';
import { similarityApi } from './api';
import { QueryNotice } from './ReportPanel';
import { percentage, statusLabels, useSimilarityScope } from './state';

const selectClass = 'max-w-full rounded-md border bg-transparent p-2 text-sm';

export function PanelSimilarity({ scheduleId }: { scheduleId: string }) {
  const [open, setOpen] = useState(false);
  const scope = useSimilarityScope();
  const summary = useQuery({
    queryKey: [...scope, 'panel-summary', scheduleId],
    queryFn: ({ signal }) => similarityApi.panelSummary(scheduleId, signal),
    enabled: open, staleTime: 0, refetchOnWindowFocus: true,
  });
  const result = summary.data;
  return <>
    <Button size="sm" variant="outline" onClick={() => setOpen(true)}>Xem tóm tắt tương đồng</Button>
    <EntityDrawer open={open} onOpenChange={setOpen} title="Tóm tắt tương đồng" subtitle="Kết quả theo phiên bản đã gắn cho phiên bảo vệ.">
      <QueryNotice pending={summary.isPending} error={summary.error} retry={() => void summary.refetch()} />
      {result && (result.state === 'NOT_RUN'
        ? <p>Chưa có báo cáo cho phiên bảo vệ này.</p>
        : <dl className="space-y-2 text-sm">
          <div><dt>Phiên bản được gắn</dt><dd className="break-all">{result.version_id}</dd></div>
          <div><dt>Tương đồng từ vựng</dt><dd>{percentage(result.lexical_percent)}</dd></div>
          <div><dt>Trạng thái</dt><dd>{statusLabels[result.lexical_status ?? result.state ?? 'NOT_RUN']}</dd></div>
          {result.freshness && <div><dt>Hiệu lực</dt><dd>{statusLabels[result.freshness]}</dd></div>}
        </dl>)}
    </EntityDrawer>
  </>;
}

export function PanelBindingButton({ schedule }: { schedule: DefenseSchedule }) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState('');
  const scope = useSimilarityScope();
  const submissions = useQuery({
    queryKey: [...scope, 'panel-versions', schedule.assignment_id],
    queryFn: ({ signal }) => thesesApi.getThesisSubmission(schedule.assignment_id, signal),
    enabled: open,
  });
  const binding = useMutation({
    mutationFn: (id: string) => similarityApi.bind(schedule.id, id),
  });
  return <>
    <Button size="sm" variant="outline" onClick={() => { binding.reset(); setSelected(''); setOpen(true); }}>Gắn phiên bản tương đồng</Button>
    <EntityDrawer open={open} onOpenChange={setOpen} title="Gắn phiên bản cho Hội đồng" subtitle={schedule.topic_title}>
      <QueryNotice pending={submissions.isPending} error={submissions.error} retry={() => void submissions.refetch()} />
      {submissions.data && <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); binding.mutate(selected); }}>
        <label className="grid gap-1 text-sm">Phiên bản bài nộp
          <select className={selectClass} value={selected} required onChange={(event) => { binding.reset(); setSelected(event.target.value); }}>
            <option value="">Chọn phiên bản</option>
            {submissions.data.versions.map((version) => <option value={version.id} key={version.id}>Phiên bản {version.revision_no}</option>)}
          </select>
        </label>
        <Button type="submit" disabled={!selected || binding.isPending}>Gắn phiên bản</Button>
        <QueryNotice pending={binding.isPending} error={binding.error} retry={() => binding.mutate(selected)} />
        {binding.isSuccess && <p role="status">Đã gắn phiên bản cho phiên bảo vệ.</p>}
      </form>}
    </EntityDrawer>
  </>;
}

export function TrainingSimilarityPage() {
  const [offering, setOffering] = useState('');
  const scope = useSimilarityScope();
  const offerings = useQuery({
    queryKey: [...scope, 'statistics-offerings'],
    queryFn: ({ signal }) => gradesApi.getAcademicOfferings({ signal }),
  });
  const stats = useQuery({
    queryKey: [...scope, 'statistics', offering],
    queryFn: ({ signal }) => similarityApi.stats(offering, signal),
    enabled: Boolean(offering),
  });
  return <div className="space-y-4">
    <PageHeader title="Thống kê tương đồng" />
    <QueryNotice pending={offerings.isPending} error={offerings.error} retry={() => void offerings.refetch()} />
    <label className="grid gap-1 text-sm">Lớp học phần
      <select className={selectClass} value={offering} onChange={(event) => setOffering(event.target.value)}>
        <option value="">Chọn lớp học phần</option>
        {offerings.data?.offerings.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </label>
    {offering && <QueryNotice pending={stats.isPending} error={stats.error} retry={() => void stats.refetch()} />}
    {stats.data && (stats.data.suppressed
      ? <p role="status">Quy mô nhóm chưa đạt ngưỡng công bố thống kê.</p>
      : <dl className="space-y-2 text-sm">
        <div><dt>Số bài nộp có báo cáo đủ điều kiện</dt><dd>{stats.data.count}</dd></div>
        <div><dt>Tương đồng từ vựng trung bình</dt><dd>{percentage(stats.data.average_lexical_percent)}</dd></div>
      </dl>)}
  </div>;
}
