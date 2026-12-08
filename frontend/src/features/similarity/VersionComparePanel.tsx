import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { FormField, Select } from '../../components/ui/input';
import { similarityApi, similarityMessage } from './api';
import { QueryNotice } from './ReportPanel';
import { CHECK_SCOPE_LABEL, percentage, useSimilarityScope } from './state';

export interface VersionOption {
  version_id: string;
  revision_no: number;
}

export function VersionComparePanel({
  currentVersionId,
  versions,
}: {
  currentVersionId: string;
  versions: VersionOption[];
}) {
  const others = versions.filter((v) => v.version_id !== currentVersionId);
  const [otherId, setOtherId] = useState(others[0]?.version_id ?? '');
  useEffect(() => {
    if (!others.some((v) => v.version_id === otherId)) {
      setOtherId(others[0]?.version_id ?? '');
    }
  }, [currentVersionId, otherId, others]);

  const scope = useSimilarityScope();
  const compareQuery = useQuery({
    queryKey: [...scope, 'compare', currentVersionId, otherId],
    queryFn: ({ signal }) => similarityApi.compare(currentVersionId, otherId, signal),
    enabled: Boolean(otherId && otherId !== currentVersionId),
    retry: false,
  });

  if (others.length === 0) return null;

  const data = compareQuery.data;
  const delta = data?.delta_lexical_percent;

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3 dark:border-slate-700 dark:bg-slate-800/50">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <FormField label="So sánh với phiên bản khác (v1 ↔ v2)">
          <Select
            aria-label="So sánh với phiên bản khác"
            value={otherId}
            onChange={(e) => setOtherId(e.target.value)}
          >
            {others.map((v) => (
              <option key={v.version_id} value={v.version_id}>
                Phiên bản v{v.revision_no}
              </option>
            ))}
          </Select>
        </FormField>
      </div>

      <QueryNotice pending={compareQuery.isPending} error={compareQuery.error} retry={() => void compareQuery.refetch()} />

      {data && (
        <div className="space-y-3 text-xs">
          {data.warnings.length > 0 && (
            <ul className="space-y-1 rounded bg-amber-50 p-2 text-amber-900 dark:bg-amber-950/50 dark:text-amber-200">
              {data.warnings.map((w) => <li key={w}>{similarityMessage(w, w)}</li>)}
            </ul>
          )}
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <div className="rounded bg-white p-2 dark:bg-slate-900">
              <span className="text-slate-500">Phiên bản đối chiếu</span>
              <p className="font-semibold">
                {percentage(data.other_report.lexical_percent)} ({CHECK_SCOPE_LABEL[data.other_report.check_scope ?? 'INTERNAL']})
              </p>
            </div>
            <div className="rounded bg-white p-2 dark:bg-slate-900">
              <span className="text-slate-500">Phiên bản đang xem</span>
              <p className="font-semibold">
                {percentage(data.target_report.lexical_percent)} ({CHECK_SCOPE_LABEL[data.target_report.check_scope ?? 'INTERNAL']})
              </p>
            </div>
            <div className="rounded bg-white p-2 dark:bg-slate-900">
              <span className="text-slate-500">Biến động tỷ lệ</span>
              <p className={`font-semibold ${delta != null && delta < 0 ? 'text-emerald-700 dark:text-emerald-300' : delta != null && delta > 0 ? 'text-rose-700 dark:text-rose-300' : ''}`}>
                {delta == null ? '—' : `${delta > 0 ? '+' : ''}${delta.toFixed(2)}%`}
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <div className="rounded border border-emerald-200 bg-emerald-50/50 p-2 dark:border-emerald-900 dark:bg-emerald-950/30">
              <p className="font-semibold text-emerald-800 dark:text-emerald-200">Đã khắc phục ({data.resolved_matches.length})</p>
              <ul className="mt-1 space-y-1">
                {data.resolved_matches.slice(0, 3).map((m) => (
                  <li key={m.id} className="line-clamp-2 text-slate-600 dark:text-slate-300">{m.target_excerpt}</li>
                ))}
              </ul>
            </div>
            <div className="rounded border border-rose-200 bg-rose-50/50 p-2 dark:border-rose-900 dark:bg-rose-950/30">
              <p className="font-semibold text-rose-800 dark:text-rose-200">Mới phát sinh ({data.new_matches.length})</p>
              <ul className="mt-1 space-y-1">
                {data.new_matches.slice(0, 3).map((m) => (
                  <li key={m.id} className="line-clamp-2 text-slate-600 dark:text-slate-300">{m.target_excerpt}</li>
                ))}
              </ul>
            </div>
            <div className="rounded border border-slate-200 bg-white p-2 dark:border-slate-700 dark:bg-slate-900">
              <p className="font-semibold text-slate-700 dark:text-slate-200">Vẫn tồn tại ({data.persisted_matches.length})</p>
              <ul className="mt-1 space-y-1">
                {data.persisted_matches.slice(0, 3).map((m) => (
                  <li key={m.id} className="line-clamp-2 text-slate-600 dark:text-slate-300">{m.target_excerpt}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
