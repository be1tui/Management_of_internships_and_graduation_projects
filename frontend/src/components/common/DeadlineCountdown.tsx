import React, { useEffect, useState } from 'react';
import { Clock } from 'lucide-react';
import { formatDateTimeVN, getCountdownParts } from '../../lib/format';

export function DeadlineCountdown({
  targetIso,
  label,
  compact = false,
}: {
  targetIso: string | null | undefined;
  label?: string;
  compact?: boolean;
}) {
  const [parts, setParts] = useState(() => getCountdownParts(targetIso));

  useEffect(() => {
    setParts(getCountdownParts(targetIso));
    const id = window.setInterval(() => {
      setParts(getCountdownParts(targetIso));
    }, 1000);
    return () => window.clearInterval(id);
  }, [targetIso]);

  if (!targetIso) return null;

  const isUrgent = !parts.expired && parts.days === 0 && parts.hours < 24;

  const text = parts.expired
    ? 'Đã quá hạn'
    : parts.days > 0
      ? `Còn ${parts.days} ngày ${String(parts.hours).padStart(2, '0')} giờ`
      : `Còn ${String(parts.hours).padStart(2, '0')}:${String(parts.minutes).padStart(2, '0')}:${String(parts.seconds).padStart(2, '0')}`;

  if (compact) {
    return (
      <span
        className={`inline-flex items-center gap-1.5 text-xs font-medium tabular-nums ${
          parts.expired || isUrgent
            ? 'text-rose-600 dark:text-rose-400'
            : 'text-amber-700 dark:text-amber-300'
        }`}
        title={`Hạn chót: ${formatDateTimeVN(targetIso)}`}
      >
        <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{text}</span>
      </span>
    );
  }

  return (
    <div
      className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs tabular-nums ${
        parts.expired || isUrgent
          ? 'border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300'
          : 'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300'
      }`}
    >
      <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>
        {label ? `${label}: ` : ''}
        <strong className="font-semibold">{text}</strong> · {formatDateTimeVN(targetIso)}
      </span>
    </div>
  );
}
