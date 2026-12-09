import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Archive, Lock } from 'lucide-react';
import { defensesApi, type DefenseOfferingItem } from '../../features/defenses/api';
import { Select } from '../ui/input';

export function isOfferingArchivedStatus(status?: string | null): boolean {
  return status === 'CLOSED' || status === 'ARCHIVED';
}

export function useOfferingFilter(initialOfferingId = '') {
  const [offeringId, setOfferingId] = useState(initialOfferingId);
  const [includeArchived, setIncludeArchivedState] = useState(false);

  const { data: offerings = [] } = useQuery({
    queryKey: ['defense-offerings', includeArchived],
    queryFn: () => defensesApi.listOfferings({ include_archived: includeArchived }),
  });

  const selectedOffering = useMemo(
    () => offerings.find((o) => o.id === offeringId) ?? null,
    [offerings, offeringId],
  );

  const isReadOnly = isOfferingArchivedStatus(selectedOffering?.status);

  const setIncludeArchived = (checked: boolean) => {
    setIncludeArchivedState(checked);
    if (!checked && isOfferingArchivedStatus(selectedOffering?.status)) {
      setOfferingId('');
    }
  };

  return {
    offeringId,
    setOfferingId,
    includeArchived,
    setIncludeArchived,
    offerings,
    selectedOffering,
    isReadOnly,
  };
}

interface OfferingFilterBarProps {
  offeringId: string;
  onOfferingChange: (id: string) => void;
  includeArchived: boolean;
  onIncludeArchivedChange: (checked: boolean) => void;
  offerings?: DefenseOfferingItem[];
  isReadOnly?: boolean;
  allLabel?: string;
  compact?: boolean;
}

export function OfferingFilterBar({
  offeringId,
  onOfferingChange,
  includeArchived,
  onIncludeArchivedChange,
  offerings: externalOfferings,
  isReadOnly: externalReadOnly,
  allLabel,
  compact = false,
}: OfferingFilterBarProps) {
  const { data: fetchedOfferings = [] } = useQuery({
    queryKey: ['defense-offerings', includeArchived],
    queryFn: () => defensesApi.listOfferings({ include_archived: includeArchived }),
    enabled: externalOfferings === undefined,
  });

  const offerings = externalOfferings ?? fetchedOfferings;
  const selectedOffering = offerings.find((o) => o.id === offeringId) ?? null;
  const isReadOnly = externalReadOnly ?? isOfferingArchivedStatus(selectedOffering?.status);

  const handleToggleArchived = (checked: boolean) => {
    onIncludeArchivedChange(checked);
    if (!checked && isOfferingArchivedStatus(selectedOffering?.status)) {
      onOfferingChange('');
    }
  };

  return (
    <div className={compact ? 'space-y-2' : 'space-y-2.5'}>
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-[240px] flex-1 sm:flex-initial">
          <Select
            aria-label="Chọn đợt học phần"
            value={offeringId}
            onChange={(e) => onOfferingChange(e.target.value)}
          >
            <option value="">
              {allLabel ?? (includeArchived ? 'Tất cả đợt học phần' : 'Tất cả đợt đang mở')}
            </option>
            {offerings.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
                {o.status === 'CLOSED'
                  ? ' (Đã đóng)'
                  : o.status === 'ARCHIVED'
                    ? ' (Lưu trữ)'
                    : ''}
              </option>
            ))}
          </Select>
        </div>

        <label className="inline-flex cursor-pointer select-none items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800">
          <input
            type="checkbox"
            checked={includeArchived}
            onChange={(e) => handleToggleArchived(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
          />
          <Archive className="h-3.5 w-3.5 text-slate-400" />
          <span>Hiển thị đợt đã đóng / lưu trữ</span>
        </label>
      </div>

      {isReadOnly && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-800/70 dark:bg-amber-950/30 dark:text-amber-200">
          <Lock className="h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
          <span>
            Đợt học phần này đã đóng / lưu trữ — <strong>Chế độ chỉ xem</strong> (không thể chỉnh
            sửa, chấm điểm hoặc phê duyệt).
          </span>
        </div>
      )}
    </div>
  );
}
