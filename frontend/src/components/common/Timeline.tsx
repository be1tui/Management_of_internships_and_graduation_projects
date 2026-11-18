import React from 'react';
import { formatDateTimeVN } from '../../lib/format';
import { StatusBadge } from './StatusBadge';

export interface TimelineEntry {
  id: string;
  title: string;
  status?: string;
  actor: string;
  timestamp: string;
  note?: string | null;
}

export function Timeline({ items }: { items: TimelineEntry[] }) {
  if (items.length === 0) {
    return (
      <p className="text-sm text-slate-500 dark:text-slate-400">
        Chưa có sự kiện nào được ghi nhận.
      </p>
    );
  }

  return (
    <ol className="relative space-y-4 before:absolute before:left-[7px] before:top-2 before:bottom-2 before:w-px before:bg-slate-200 dark:before:bg-slate-800">
      {items.map((item) => (
        <li key={item.id} className="relative pl-6">
          <span className="absolute left-0 top-1.5 h-3.5 w-3.5 rounded-full border-2 border-indigo-600 dark:border-indigo-400 bg-white dark:bg-slate-900" />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                {item.title}
              </span>
              {item.status && <StatusBadge status={item.status} />}
            </div>
            <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
              {formatDateTimeVN(item.timestamp)}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Thực hiện: {item.actor}
          </p>
          {item.note && (
            <p className="mt-1.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 px-3 py-2 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
              {item.note}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}
