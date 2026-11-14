import { useState } from 'react';

export function useServerTable(defaultSortKey = 'created_at', defaultSortDir: 'asc' | 'desc' = 'desc', pageSize = 10) {
  const [state, setState] = useState({ page: 1, search: '', sortKey: defaultSortKey, sortDir: defaultSortDir });
  return {
    ...state,
    pageSize,
    params: { page: state.page, page_size: pageSize, search: state.search || undefined, sort: `${state.sortDir === 'desc' ? '-' : ''}${state.sortKey}` },
    onPageChange: (page: number) => setState(previous => ({ ...previous, page })),
    onSearchChange: (search: string) => setState(previous => ({ ...previous, search, page: 1 })),
    onSortChange: (sortKey: string, sortDir: 'asc' | 'desc') => setState(previous => ({ ...previous, sortKey, sortDir, page: 1 })),
    resetPage: () => setState(previous => ({ ...previous, page: 1 })),
  };
}
