import React from 'react';
import { History } from 'lucide-react';
import { Timeline, type TimelineEntry } from './Timeline';

export function AuditHistory({
  title = 'Lịch sử phê duyệt & thay đổi',
  entries,
}: {
  title?: string;
  entries: TimelineEntry[];
}) {
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
        <History className="h-3.5 w-3.5" aria-hidden="true" />
        <span>{title}</span>
      </div>
      <Timeline items={entries} />
    </div>
  );
}
