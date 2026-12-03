import { useMemo, useRef, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ExternalLink, Filter } from 'lucide-react';
import { Button } from '../../components/ui/button';
import {
  similarityApi,
  similarityError,
  type Match,
  type RecalculateFilter,
  type RecalculatedResult,
  type Report,
  type SourceCategory,
} from './api';
import { SOURCE_CATEGORY_LABEL, percentage, useSimilarityScope } from './state';

type MatchType = 'EXACT' | 'NEAR_EXACT' | 'SEMANTIC';

interface BlockHighlight {
  start: number;
  end: number;
  matchId: string;
  type: MatchType;
  sourceLabel: string;
}

const MATCH_STYLE: Record<MatchType, string> = {
  EXACT: 'bg-rose-200/80 text-rose-950 ring-1 ring-rose-400 dark:bg-rose-900/60 dark:text-rose-100',
  NEAR_EXACT: 'bg-amber-200/80 text-amber-950 ring-1 ring-amber-400 dark:bg-amber-900/60 dark:text-amber-100',
  SEMANTIC: 'bg-violet-200/80 text-violet-950 ring-1 ring-violet-400 dark:bg-violet-900/60 dark:text-violet-100',
};

const MATCH_LABEL: Record<MatchType, string> = {
  EXACT: 'Trùng nguyên văn',
  NEAR_EXACT: 'Gần trùng',
  SEMANTIC: 'Ngữ nghĩa / diễn đạt lại',
};

function renderBlockSegments(text: string, spans: BlockHighlight[], activeMatchId: string | null, onSelect: (id: string) => void) {
  const points = Array.from(text);
  if (spans.length === 0) return points.join('');
  // Flatten disjoint visual runs sorted by start; earliest / EXACT wins overlaps visually
  const ordered = [...spans].sort((a, b) => a.start - b.start || (a.type === 'EXACT' ? -1 : 1));
  const nodes: ReactNode[] = [];
  let cursor = 0;
  for (let i = 0; i < ordered.length; i += 1) {
    const span = ordered[i];
    const start = Math.max(cursor, Math.min(span.start, points.length));
    const end = Math.max(start, Math.min(span.end, points.length));
    if (start > cursor) {
      nodes.push(<span key={`t-${i}-${cursor}`}>{points.slice(cursor, start).join('')}</span>);
    }
    if (end > start) {
      const selected = activeMatchId === span.matchId;
      nodes.push(
        <mark
          key={`m-${i}-${span.matchId}-${start}`}
          role="button"
          tabIndex={0}
          onClick={() => onSelect(span.matchId)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              onSelect(span.matchId);
            }
          }}
          title={`${span.sourceLabel} · ${MATCH_LABEL[span.type]}`}
          className={`cursor-pointer rounded px-0.5 transition ${MATCH_STYLE[span.type]} ${selected ? 'ring-2 ring-indigo-600 underline' : ''}`}
        >
          {points.slice(start, end).join('')}
        </mark>,
      );
      cursor = end;
    }
  }
  if (cursor < points.length) {
    nodes.push(<span key={`tail-${cursor}`}>{points.slice(cursor).join('')}</span>);
  }
  return nodes;
}

function WordDiff({ target, source }: { target: string; source: string }) {
  const sourceWords = useMemo(
    () => new Set(source.toLowerCase().split(/\s+/).map((w) => w.replace(/[^\p{L}\p{N}]/gu, '')).filter(Boolean)),
    [source],
  );
  const tokens = target.split(/(\s+)/);
  return (
    <div className="space-y-1 rounded border border-slate-200 bg-white p-2 text-xs dark:border-slate-700 dark:bg-slate-900">
      <p className="font-semibold text-slate-500">Đối chiếu từng từ (bài nộp ↔ nguồn công khai)</p>
      <p className="leading-relaxed break-words">
        {tokens.map((part, idx) => {
          const clean = part.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
          const shared = clean && sourceWords.has(clean);
          return shared
            ? <span key={idx} className="rounded bg-emerald-100 px-0.5 text-emerald-950 dark:bg-emerald-900/50 dark:text-emerald-100">{part}</span>
            : <span key={idx}>{part}</span>;
        })}
      </p>
      <p className="border-t border-slate-100 pt-1 text-slate-600 dark:border-slate-800 dark:text-slate-300">{source}</p>
    </div>
  );
}

export function TurnitinViewer({ report }: { report: Report }) {
  const scope = useSimilarityScope();
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);
  const [excludedCategories, setExcludedCategories] = useState<SourceCategory[]>([]);
  const [excludedTypes, setExcludedTypes] = useState<MatchType[]>([]);
  const [minMatchTokens, setMinMatchTokens] = useState<number>(1);
  const [excludedLabels, setExcludedLabels] = useState<string[]>([]);
  const [recalc, setRecalc] = useState<RecalculatedResult | null>(null);
  const [recalcBusy, setRecalcBusy] = useState(false);
  const [recalcError, setRecalcError] = useState('');
  const [diffMatchId, setDiffMatchId] = useState<string | null>(null);

  const blockRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const cardRefs = useRef<Record<string, HTMLElement | null>>({});

  const docQuery = useQuery({
    queryKey: [...scope, 'report-doc', report.report_id],
    queryFn: ({ signal }) => similarityApi.document(report.report_id, signal),
    enabled: !report.redacted,
    staleTime: 60_000,
  });
  const allMatchesQuery = useQuery({
    queryKey: [...scope, 'viewer-matches', report.report_id],
    queryFn: ({ signal }) => similarityApi.matches(report.report_id, 1, signal, 200),
    enabled: !report.redacted,
    staleTime: 60_000,
  });

  const allMatches = allMatchesQuery.data?.data ?? [];
  const keptIdSet = useMemo(
    () => (recalc ? new Set(recalc.kept_match_ids) : null),
    [recalc],
  );
  const visibleMatches = useMemo(
    () => (keptIdSet ? allMatches.filter((m) => keptIdSet.has(m.id)) : allMatches),
    [allMatches, keptIdSet],
  );

  const spansByBlock = useMemo(() => {
    const map: Record<string, BlockHighlight[]> = {};
    for (const m of visibleMatches) {
      for (const [blockId, start, end] of m.target_locations ?? []) {
        map[blockId] = map[blockId] ?? [];
        map[blockId].push({
          start,
          end,
          matchId: m.id,
          type: m.type,
          sourceLabel: m.source_label,
        });
      }
    }
    return map;
  }, [visibleMatches]);

  async function applyFilter(next: {
    cats?: SourceCategory[];
    types?: MatchType[];
    minTok?: number;
    labels?: string[];
  }) {
    const cats = next.cats ?? excludedCategories;
    const types = next.types ?? excludedTypes;
    const minTok = next.minTok ?? minMatchTokens;
    const labels = next.labels ?? excludedLabels;
    setExcludedCategories(cats);
    setExcludedTypes(types);
    setMinMatchTokens(minTok);
    setExcludedLabels(labels);
    setRecalcBusy(true);
    setRecalcError('');
    try {
      const filterPayload: RecalculateFilter = {
        exclude_categories: cats,
        exclude_match_types: types,
        min_match_tokens: minTok,
        exclude_source_labels: labels,
      };
      const result = await similarityApi.recalculate(report.report_id, filterPayload);
      setRecalc(result);
    } catch (err) {
      setRecalcError(similarityError(err));
    } finally {
      setRecalcBusy(false);
    }
  }

  function focusMatch(match: Match) {
    setSelectedMatchId(match.id);
    const firstLoc = match.target_locations?.[0];
    if (firstLoc) {
      blockRefs.current[firstLoc[0]]?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }

  function selectFromMark(matchId: string) {
    setSelectedMatchId(matchId);
    cardRefs.current[matchId]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  const blocks = docQuery.data?.blocks ?? [];

  const pages = useMemo(() => {
    const grouped = new Map<string, typeof blocks>();
    for (const blk of blocks) {
      const key = blk.page != null ? `Trang ${blk.page}` : 'Nội dung văn bản';
      const arr = grouped.get(key) ?? [];
      arr.push(blk);
      grouped.set(key, arr);
    }
    return Array.from(grouped.entries());
  }, [blocks]);

  if (report.redacted) {
    return <p className="text-sm text-slate-500">Nội dung chi tiết đang bị ẩn theo chính sách bảo mật nguồn.</p>;
  }

  const displayedPercent = recalc ? recalc.lexical_percent : report.lexical_percent;
  const displayedBreakdown = recalc?.source_breakdown ?? report.source_breakdown;

  return (
    <div className="space-y-3" data-testid="turnitin-viewer">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-indigo-200 bg-indigo-50/70 p-3 text-xs dark:border-indigo-900 dark:bg-indigo-950/30">
        <div className="flex flex-wrap items-center gap-3">
          <span>
            Tỷ lệ đang hiển thị:{' '}
            <strong className="text-base text-indigo-700 dark:text-indigo-300" data-testid="recalculated-percent">
              {percentage(displayedPercent)}
            </strong>
          </span>
          {recalc && (
            <span className="text-slate-600 dark:text-slate-300">
              (Đã lọc loại trừ {recalc.excluded_match_count} đoạn · giữ {recalc.kept_match_count} đoạn)
            </span>
          )}
          {displayedBreakdown && (
            <span className="text-slate-600 dark:text-slate-300">
              Nội bộ: {percentage(displayedBreakdown.internal_percent)} · Học thuật: {percentage(displayedBreakdown.academic_percent)} · Internet: {percentage(displayedBreakdown.internet_percent)}
            </span>
          )}
        </div>
        {recalcBusy && <span className="text-indigo-700 dark:text-indigo-300">Đang tính lại...</span>}
      </div>
      {recalcError && <p role="alert" className="text-xs text-rose-700">{recalcError}</p>}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        {/* Cột trái: Tài liệu theo trang */}
        <div className="max-h-[540px] space-y-4 overflow-y-auto rounded-lg border border-slate-200 bg-white p-4 text-sm dark:border-slate-700 dark:bg-slate-900">
          {docQuery.isPending && <p className="text-xs text-slate-500">Đang tải nội dung tài liệu...</p>}
          {!docQuery.isPending && blocks.length === 0 && (
            <p className="text-xs text-slate-500">Báo cáo cũ chưa lưu cấu trúc khối văn bản 2 cột. Vui lòng kiểm tra lại để kích hoạt Document Viewer.</p>
          )}
          {pages.map(([pageLabel, pageBlocks]) => (
            <div key={pageLabel} className="space-y-2">
              <div className="sticky top-0 z-10 border-b border-slate-100 bg-white/95 py-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:border-slate-800 dark:bg-slate-900/95">
                {pageLabel}
              </div>
              {pageBlocks.map((block) => {
                const blockSpans = spansByBlock[block.id] ?? [];
                const hasMatch = blockSpans.length > 0;
                const isExcludedBlock = block.kind === 'reference' || block.kind === 'toc' || block.kind === 'header' || block.kind === 'footer';
                return (
                  <div
                    key={block.id}
                    ref={(el) => { blockRefs.current[block.id] = el; }}
                    className={`rounded px-2 py-1 leading-relaxed break-words ${
                      block.kind === 'heading' ? 'font-semibold text-slate-900 dark:text-slate-100' : ''
                    } ${isExcludedBlock ? 'text-slate-400 italic' : 'text-slate-800 dark:text-slate-200'} ${
                      hasMatch ? 'border-l-2 border-rose-400 bg-slate-50/60 dark:bg-slate-800/40' : ''
                    }`}
                  >
                    {renderBlockSegments(block.text, blockSpans, selectedMatchId, selectFromMark)}
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        {/* Cột phải: Bộ lọc động + Thẻ nguồn đối chiếu */}
        <div className="max-h-[540px] space-y-3 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800/60">
          <div className="space-y-2 rounded-md border border-slate-200 bg-white p-2.5 text-xs dark:border-slate-700 dark:bg-slate-900">
            <div className="flex items-center justify-between font-semibold text-slate-700 dark:text-slate-200">
              <span className="flex items-center gap-1.5"><Filter className="h-3.5 w-3.5" /> Bộ lọc loại trừ tức thì</span>
              {(excludedCategories.length > 0 || excludedTypes.length > 0 || minMatchTokens > 1 || excludedLabels.length > 0) && (
                <button
                  type="button"
                  onClick={() => void applyFilter({ cats: [], types: [], minTok: 1, labels: [] })}
                  className="text-indigo-600 underline dark:text-indigo-400"
                >
                  Đặt lại
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {(['INTERNAL', 'ACADEMIC', 'INTERNET'] as SourceCategory[]).map((cat) => {
                const included = !excludedCategories.includes(cat);
                return (
                  <label key={cat} className="inline-flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={included}
                      onChange={(e) => {
                        const next = e.target.checked
                          ? excludedCategories.filter((c) => c !== cat)
                          : [...excludedCategories, cat];
                        void applyFilter({ cats: next });
                      }}
                    />
                    {SOURCE_CATEGORY_LABEL[cat]}
                  </label>
                );
              })}
            </div>
            <div className="flex flex-wrap gap-2">
              {(['EXACT', 'NEAR_EXACT', 'SEMANTIC'] as MatchType[]).map((kind) => {
                const included = !excludedTypes.includes(kind);
                return (
                  <label key={kind} className="inline-flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={included}
                      onChange={(e) => {
                        const next = e.target.checked
                          ? excludedTypes.filter((t) => t !== kind)
                          : [...excludedTypes, kind];
                        void applyFilter({ types: next });
                      }}
                    />
                    {MATCH_LABEL[kind]}
                  </label>
                );
              })}
            </div>
            <label className="flex items-center gap-2">
              <span>Tối thiểu (từ):</span>
              <select
                aria-label="Số từ khớp tối thiểu"
                className="rounded border border-slate-300 bg-transparent px-1.5 py-0.5 text-xs dark:border-slate-600"
                value={minMatchTokens}
                onChange={(e) => void applyFilter({ minTok: Number(e.target.value) })}
              >
                <option value={1}>≥ 1 từ</option>
                <option value={8}>≥ 8 từ</option>
                <option value={12}>≥ 12 từ</option>
                <option value={20}>≥ 20 từ</option>
              </select>
            </label>
          </div>

          {visibleMatches.length === 0 && (
            <p className="text-xs text-slate-500">Không còn đoạn trùng khớp nào sau khi áp dụng bộ lọc.</p>
          )}
          {visibleMatches.map((m) => {
            const selected = selectedMatchId === m.id;
            const cat = m.source_category ?? 'INTERNAL';
            return (
              <article
                key={m.id}
                ref={(el) => { cardRefs.current[m.id] = el; }}
                className={`space-y-1.5 rounded-md border p-2.5 text-xs transition ${
                  selected
                    ? 'border-indigo-500 bg-indigo-50/70 ring-1 ring-indigo-500 dark:bg-indigo-950/40'
                    : 'border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => focusMatch(m)}
                    className="text-left font-semibold text-slate-900 hover:underline dark:text-slate-100"
                  >
                    {cat === 'INTERNAL' ? m.source_label.replace(/^Nguon-/, 'Nguồn ') : (m.source_title ?? m.source_domain ?? m.source_label)}
                  </button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-6 px-1.5 text-[11px] text-slate-500"
                    onClick={() => void applyFilter({ labels: [...excludedLabels, m.source_label] })}
                    title="Loại trừ nguồn này khỏi tỷ lệ tạm tính"
                  >
                    Loại nguồn
                  </Button>
                </div>
                <p className="text-[11px] text-slate-500">
                  {SOURCE_CATEGORY_LABEL[cat]} · {MATCH_LABEL[m.type]} · {m.matched_tokens ?? '?'} từ
                </p>
                {cat !== 'INTERNAL' && m.source_url && (
                  <a
                    href={m.source_url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="inline-flex items-center gap-1 break-all text-[11px] text-indigo-700 underline dark:text-indigo-300"
                  >
                    {m.source_doi ? `DOI: ${m.source_doi}` : m.source_domain ?? m.source_url}
                    <ExternalLink className="h-3 w-3 shrink-0" />
                  </a>
                )}
                {m.target_excerpt && <p className="line-clamp-2 text-slate-700 dark:text-slate-300">{m.target_excerpt}</p>}
                {cat !== 'INTERNAL' && m.public_source_excerpt && m.target_excerpt && (
                  <div>
                    <button
                      type="button"
                      className="text-[11px] font-medium text-indigo-600 underline dark:text-indigo-400"
                      onClick={() => setDiffMatchId((prev) => (prev === m.id ? null : m.id))}
                    >
                      {diffMatchId === m.id ? 'Ẩn diff từng từ' : 'So khớp từng từ'}
                    </button>
                    {diffMatchId === m.id && <WordDiff target={m.target_excerpt} source={m.public_source_excerpt} />}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      </div>
    </div>
  );
}
