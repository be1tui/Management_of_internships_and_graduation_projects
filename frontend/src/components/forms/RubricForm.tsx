import React from 'react';
import { computeRubricScore } from '../../lib/business-rules';
import { formatScore } from '../../lib/format';
import {
  RUBRIC_LEVEL_GUIDE,
  VINH_ADVISOR_RUBRIC_A12,
  VINH_COUNCIL_RUBRIC_A22,
  VINH_REVIEWER_RUBRIC_A21,
} from '../../lib/vinh-rubrics';
import type { RubricCriterionItem } from '../../types';

export const DEFAULT_ADVISOR_RUBRIC: RubricCriterionItem[] = VINH_ADVISOR_RUBRIC_A12;
export const DEFAULT_REVIEWER_RUBRIC: RubricCriterionItem[] = VINH_REVIEWER_RUBRIC_A21;
export const DEFAULT_COUNCIL_RUBRIC: RubricCriterionItem[] = VINH_COUNCIL_RUBRIC_A22;

export function toRubricPayload(items: RubricCriterionItem[]) {
  return items.map((item) => {
    const criterionText = (item.criterion || item.label || item.criterion_code || 'Tiêu chí').trim();
    if (typeof item.max_score === 'number' && item.max_score > 0 && typeof item.score === 'number') {
      const clampedScore = Math.max(0, Math.min(item.max_score, Number(item.score) || 0));
      return {
        criterion_code: item.criterion_code,
        criterion: criterionText,
        label: item.label || criterionText,
        max_score: item.max_score,
        score: Math.round(clampedScore * 100) / 100,
        weight: item.weight ?? Math.round((item.max_score / 10) * 10000) / 10000,
        achieved: item.achieved,
        clo_required: Boolean(item.clo_required),
        comment: item.comment ?? null,
      };
    }
    const maxScore = Math.round((item.weight || 0.25) * 10 * 100) / 100;
    const raw = Math.max(0, Math.min(10, Number(item.raw_score) || 0));
    const weightedScore = Math.round(raw * (item.weight || 0) * 100) / 100;
    return {
      criterion_code: item.criterion_code,
      criterion: criterionText,
      label: item.label || criterionText,
      max_score: maxScore > 0 ? maxScore : 10,
      score: Math.min(maxScore > 0 ? maxScore : 10, weightedScore),
      weight: item.weight,
      raw_score: raw,
      achieved: item.achieved,
      clo_required: Boolean(item.clo_required),
      comment: item.comment ?? null,
    };
  });
}

export interface RubricFormProps {
  items: RubricCriterionItem[];
  onChange: (items: RubricCriterionItem[]) => void;
  readOnly?: boolean;
  mode?: 'points' | 'binary';
  showLevelGuide?: boolean;
  title?: string;
}

export function RubricForm({
  items,
  onChange,
  readOnly = false,
  mode = 'points',
  showLevelGuide = false,
  title = 'Bảng chấm điểm theo Rubric chuẩn ĐH Vinh',
}: RubricFormProps) {
  const total = computeRubricScore(items);

  const handleDirectScoreChange = (idx: number, raw: string) => {
    const target = items[idx];
    const maxSc = target.max_score ?? 10;
    const val = Math.max(0, Math.min(maxSc, Number(raw) || 0));
    const next = items.map((it, i) =>
      i === idx ? { ...it, score: val, raw_score: val } : it,
    );
    onChange(next);
  };

  const handleBinaryToggle = (idx: number, achieved: boolean) => {
    const target = items[idx];
    const maxSc = target.max_score ?? 1;
    const val = achieved ? maxSc : 0;
    const next = items.map((it, i) =>
      i === idx ? { ...it, achieved, score: val, raw_score: val } : it,
    );
    onChange(next);
  };

  const handleCommentChange = (idx: number, comment: string) => {
    const next = items.map((it, i) => (i === idx ? { ...it, comment } : it));
    onChange(next);
  };

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/40 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h4>
        <div className="text-sm font-semibold text-indigo-600 dark:text-indigo-400 tabular-nums">
          Tổng điểm: {formatScore(total, 2)} / 10
        </div>
      </div>

      {showLevelGuide && (
        <div className="grid grid-cols-1 sm:grid-cols-5 gap-1.5 rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 p-2 text-[11px]">
          {RUBRIC_LEVEL_GUIDE.map((lvl) => (
            <div key={lvl.grade} className="rounded px-2 py-1 bg-slate-50 dark:bg-slate-950/60">
              <p className="font-semibold text-slate-800 dark:text-slate-200">
                Mức {lvl.grade} ({lvl.range})
              </p>
              <p className="text-slate-500 dark:text-slate-400">{lvl.label}</p>
            </div>
          ))}
        </div>
      )}

      <div className="space-y-2.5">
        {items.map((item, idx) => {
          const maxSc = item.max_score ?? Math.round((item.weight || 0.25) * 10 * 100) / 100;
          const currentScore =
            typeof item.score === 'number'
              ? item.score
              : Math.round((Number(item.raw_score) || 0) * (item.weight || 0) * 100) / 100;
          const isAchieved = item.achieved ?? currentScore >= maxSc;

          return (
            <div
              key={`${item.criterion_code}-${idx}`}
              className="space-y-2 rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 px-3 py-2.5"
            >
              <div className="grid grid-cols-1 sm:grid-cols-12 items-center gap-2">
                <div className="sm:col-span-7 min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                    <span className="inline-flex items-center rounded bg-indigo-50 dark:bg-indigo-950/60 px-1.5 py-0.5 text-[11px] font-semibold text-indigo-700 dark:text-indigo-300">
                      {item.criterion_code}
                    </span>
                    {item.clo_required && (
                      <span
                        className="text-rose-600 dark:text-rose-400 text-xs font-bold"
                        title="Chỉ báo bắt buộc đánh giá chuẩn đầu ra CLO"
                      >
                        * CLO
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-medium text-slate-800 dark:text-slate-100">
                    {item.label || item.criterion}
                  </p>
                </div>

                {mode === 'binary' ? (
                  <div className="sm:col-span-5 flex items-center justify-end gap-2">
                    <button
                      type="button"
                      disabled={readOnly}
                      onClick={() => handleBinaryToggle(idx, true)}
                      className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                        isAchieved
                          ? 'border-emerald-600 bg-emerald-600 text-white'
                          : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'
                      } disabled:opacity-60`}
                    >
                      Đạt ({formatScore(maxSc, 1)})
                    </button>
                    <button
                      type="button"
                      disabled={readOnly}
                      onClick={() => handleBinaryToggle(idx, false)}
                      className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                        !isAchieved
                          ? 'border-rose-600 bg-rose-600 text-white'
                          : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'
                      } disabled:opacity-60`}
                    >
                      Không đạt (0)
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="sm:col-span-3 flex items-center gap-2">
                      <input
                        type="number"
                        step="0.1"
                        min={0}
                        max={maxSc}
                        disabled={readOnly}
                        value={currentScore}
                        onChange={(e) => handleDirectScoreChange(idx, e.target.value)}
                        aria-label={`Điểm ${item.label || item.criterion}`}
                        className="h-9 w-24 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 text-sm font-medium tabular-nums text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 disabled:opacity-60"
                      />
                      <span className="text-xs text-slate-400 tabular-nums">
                        / {formatScore(maxSc, 1)}
                      </span>
                    </div>
                    <div className="sm:col-span-2 text-right text-xs font-medium text-slate-600 dark:text-slate-300 tabular-nums">
                      {Math.round((maxSc / 10) * 100)}%
                    </div>
                  </>
                )}
              </div>

              {mode === 'points' && !readOnly && (
                <input
                  type="text"
                  value={item.comment ?? ''}
                  onChange={(e) => handleCommentChange(idx, e.target.value)}
                  placeholder="Ghi chú tiêu chí (tùy chọn)..."
                  className="w-full rounded border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 px-2.5 py-1 text-xs text-slate-700 dark:text-slate-300 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-indigo-500/40"
                />
              )}
              {mode === 'points' && readOnly && item.comment && (
                <p className="text-xs text-slate-500 italic">Ghi chú: {item.comment}</p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
