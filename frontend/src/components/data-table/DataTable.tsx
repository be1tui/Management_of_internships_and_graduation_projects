import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Columns3,
  Download,
  Search,
} from 'lucide-react';
import { Button } from '../ui/button';
import { EmptyState } from '../common/EmptyState';

export interface DataColumn<T> {
  key: string;
  header: string;
  sortable?: boolean;
  sortValue?: (row: T) => string | number;
  exportValue?: (row: T) => string | number;
  hideable?: boolean;
  defaultHidden?: boolean;
  align?: 'left' | 'right' | 'center';
  className?: string;
  render: (row: T) => React.ReactNode;
}

export interface DataTableProps<T> {
  data: T[];
  columns: DataColumn<T>[];
  rowKey: (row: T) => string;
  searchPlaceholder?: string;
  searchFilter?: (row: T, query: string) => boolean;
  toolbarRight?: React.ReactNode;
  pageSize?: number;
  exportFileName?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  onRowClick?: (row: T) => void;
  selectedRowKey?: string | null;
  server?: {
    page: number;
    total: number;
    search: string;
    sortKey: string | null;
    sortDir: 'asc' | 'desc';
    isLoading?: boolean;
    error?: string | null;
    onPageChange: (page: number) => void;
    onSearchChange: (search: string) => void;
    onSortChange: (key: string, direction: 'asc' | 'desc') => void;
  };
}

export function DataTable<T>({
  data,
  columns,
  rowKey,
  searchPlaceholder = 'Tìm kiếm...',
  searchFilter,
  toolbarRight,
  pageSize = 10,
  exportFileName,
  emptyTitle = 'Không có dữ liệu phù hợp',
  emptyDescription = 'Hãy thử thay đổi bộ lọc hoặc từ khóa tìm kiếm.',
  onRowClick,
  selectedRowKey,
  server,
}: DataTableProps<T>) {
  const [localSearch, setSearch] = useState('');
  const [localSortKey, setSortKey] = useState<string | null>(null);
  const [localSortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [localPage, setPage] = useState(1);
  const search = server ? server.search : localSearch;
  const sortKey = server ? server.sortKey : localSortKey;
  const sortDir = server ? server.sortDir : localSortDir;
  const page = server ? server.page : localPage;
  const [showColsMenu, setShowColsMenu] = useState(false);
  const [hiddenCols, setHiddenCols] = useState<Record<string, boolean>>(() => {
    const init: Record<string, boolean> = {};
    columns.forEach((c) => {
      if (c.defaultHidden) init[c.key] = true;
    });
    return init;
  });

  const visibleColumns = useMemo(
    () => columns.filter((c) => !hiddenCols[c.key]),
    [columns, hiddenCols],
  );

  const filtered = useMemo(() => {
    if (server) return data;
    const q = search.trim().toLowerCase();
    if (!q) return data;
    if (searchFilter) return data.filter((row) => searchFilter(row, q));
    return data.filter((row) => JSON.stringify(row).toLowerCase().includes(q));
  }, [data, search, searchFilter, server]);

  const sorted = useMemo(() => {
    if (server) return filtered;
    if (!sortKey) return filtered;
    const col = columns.find((c) => c.key === sortKey);
    if (!col) return filtered;
    const getVal = col.sortValue ?? ((r: T) => String((r as Record<string, unknown>)[col.key] ?? ''));
    return [...filtered].sort((a, b) => {
      const va = getVal(a);
      const vb = getVal(b);
      if (typeof va === 'number' && typeof vb === 'number') {
        return sortDir === 'asc' ? va - vb : vb - va;
      }
      return sortDir === 'asc'
        ? String(va).localeCompare(String(vb), 'vi')
        : String(vb).localeCompare(String(va), 'vi');
    });
  }, [filtered, sortKey, sortDir, columns, server]);

  const totalCount = server ? server.total : sorted.length;
  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));
  const safePage = server ? page : Math.min(page, totalPages);
  const pageRows = server ? sorted : sorted.slice((safePage - 1) * pageSize, safePage * pageSize);
  useEffect(() => {
    if (server && !server.isLoading && !server.error && page > totalPages) server.onPageChange(totalPages);
  }, [server, page, totalPages]);

  const handleSort = (col: DataColumn<T>) => {
    if (!col.sortable) return;
    if (server) {
      server.onSortChange(col.key, sortKey === col.key && sortDir === 'asc' ? 'desc' : 'asc');
      return;
    }
    if (sortKey === col.key) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(col.key);
      setSortDir('asc');
    }
  };

  const handleExportCsv = () => {
    const headers = visibleColumns.map((c) => `"${c.header.replace(/"/g, '""')}"`).join(',');
    const lines = sorted.map((row) =>
      visibleColumns
        .map((c) => {
          const val = c.exportValue
            ? c.exportValue(row)
            : String((row as Record<string, unknown>)[c.key] ?? '');
          return `"${String(val).replace(/"/g, '""')}"`;
        })
        .join(','),
    );
    const bom = '\uFEFF';
    const blob = new Blob([bom + [headers, ...lines].join('\n')], {
      type: 'text/csv;charset=utf-8;',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = server ? (exportFileName || 'du-lieu.csv').replace(/\.csv$/i, `-trang-${safePage}.csv`) : (exportFileName || 'du-lieu.csv');
    a.click();
    URL.revokeObjectURL(url);
  };

  const hideableCols = columns.filter((c) => c.hideable !== false);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            maxLength={server ? 200 : undefined}
            onChange={(e) => {
              if (server) { server.onSearchChange(e.target.value); return; }
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder={searchPlaceholder}
            className="h-9 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 pl-9 pr-3 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {toolbarRight}
          <div className="relative">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowColsMenu((v) => !v)}
            >
              <Columns3 className="h-3.5 w-3.5" aria-hidden="true" />
              Cột
            </Button>
            {showColsMenu && (
              <div className="absolute right-0 mt-1.5 z-20 w-52 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2 shadow-lg">
                <p className="px-2 py-1 text-xs font-semibold text-slate-500 dark:text-slate-400">
                  Hiển thị cột
                </p>
                {hideableCols.map((col) => (
                  <label
                    key={col.key}
                    className="flex items-center gap-2 rounded-md px-2 py-1.5 text-xs text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      checked={!hiddenCols[col.key]}
                      onChange={(e) =>
                        setHiddenCols((prev) => ({ ...prev, [col.key]: !e.target.checked }))
                      }
                      className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                    />
                    <span className="truncate">{col.header}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
          {exportFileName && (
            <Button variant="outline" size="sm" disabled={Boolean(server && (server.isLoading || server.error || data.length === 0))} onClick={handleExportCsv}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              {server ? 'Xuất trang hiện tại' : 'Xuất CSV'}
            </Button>
          )}
        </div>
      </div>

      {server?.error ? <p role="alert" className="text-sm text-rose-600">{server.error}</p> : server?.isLoading ? <p role="status" className="text-sm text-slate-500">Đang tải dữ liệu...</p> : pageRows.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50/80 dark:bg-slate-950/60">
                {visibleColumns.map((col) => (
                  <th
                    key={col.key}
                    scope="col"
                    className={`px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 whitespace-nowrap ${
                      col.align === 'right'
                        ? 'text-right'
                        : col.align === 'center'
                          ? 'text-center'
                          : 'text-left'
                    }`}
                  >
                    {col.sortable ? (
                      <button
                        type="button"
                        onClick={() => handleSort(col)}
                        className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100 cursor-pointer"
                      >
                        <span>{col.header}</span>
                        {sortKey === col.key ? (
                          sortDir === 'asc' ? (
                            <ArrowUp className="h-3.5 w-3.5" />
                          ) : (
                            <ArrowDown className="h-3.5 w-3.5" />
                          )
                        ) : (
                          <ArrowUpDown className="h-3.5 w-3.5 opacity-50" />
                        )}
                      </button>
                    ) : (
                      col.header
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
              {pageRows.map((row) => {
                const key = rowKey(row);
                const selected = selectedRowKey === key;
                return (
                  <tr
                    key={key}
                    onClick={onRowClick ? () => onRowClick(row) : undefined}
                    className={`transition-colors ${
                      onRowClick ? 'cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/40' : ''
                    } ${selected ? 'bg-indigo-50/70 dark:bg-indigo-950/30' : ''}`}
                  >
                    {visibleColumns.map((col) => (
                      <td
                        key={col.key}
                        className={`px-4 py-3 text-slate-700 dark:text-slate-200 align-middle ${
                          col.align === 'right'
                            ? 'text-right'
                            : col.align === 'center'
                              ? 'text-center'
                              : 'text-left'
                        } ${col.className ?? ''}`}
                      >
                        {col.render(row)}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {(totalCount > pageSize || (server && page > 1)) && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
          <span className="tabular-nums">
            Hiển thị {totalCount === 0 ? 0 : Math.min((safePage - 1) * pageSize + 1, totalCount)}–{Math.min(safePage * pageSize, totalCount)} trong{' '}
            {totalCount} bản ghi
          </span>
          <div className="flex items-center gap-1.5">
            <Button
              variant="outline"
              size="sm"
              disabled={safePage <= 1 || server?.isLoading}
              onClick={() => server ? server.onPageChange(Math.max(1, safePage - 1)) : setPage((p) => Math.max(1, p - 1))}
            >
              Trước
            </Button>
            <span className="px-2 tabular-nums">
              Trang {safePage} / {totalPages}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={safePage >= totalPages || server?.isLoading}
              onClick={() => server ? server.onPageChange(Math.min(totalPages, safePage + 1)) : setPage((p) => Math.min(totalPages, p + 1))}
            >
              Sau
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
