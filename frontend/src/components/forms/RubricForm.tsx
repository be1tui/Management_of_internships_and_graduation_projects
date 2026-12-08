import React from 'react';
import { computeRubricScore } from '../../lib/business-rules';
import { formatScore } from '../../lib/format';
import type { RubricCriterionItem } from '../../types';

export const DEFAULT_ADVISOR_RUBRIC: RubricCriterionItem[] = [
  { criterion_code: 'PROCESS', label: 'Tiến độ & thái độ thực hiện đồ án', weight: 0.25, raw_score: 8.0 },
  { criterion_code: 'TECHNICAL', label: 'Chất lượng kỹ thuật & sản phẩm hệ thống', weight: 0.45, raw_score: 8.5 },
  { criterion_code: 'REPORT', label: 'Chất lượng quyển báo cáo & trình bày', weight: 0.2, raw_score: 8.0 },
  { criterion_code: 'INDEPENDENCE', label: 'Tính chủ động & nghiên cứu độc lập', weight: 0.1, raw_score: 8.5 },
];

export const DEFAULT_COUNCIL_RUBRIC: RubricCriterionItem[] = [
  { criterion_code: 'CONTENT', label: 'Nội dung khoa học & độ phức tạp giải pháp', weight: 0.35, raw_score: 8.0 },
  { criterion_code: 'DEMO', label: 'Sản phẩm thực nghiệm & demo hệ thống', weight: 0.25, raw_score: 8.0 },
  { criterion_code: 'PRESENTATION', label: 'Kỹ năng trình bày & slide bảo vệ', weight: 0.25, raw_score: 8.0 },
  { criterion_code: 'QA', label: 'Trả lời câu hỏi phản biện & hội đồng', weight: 0.15, raw_score: 8.0 },
];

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
  title?: string;
}

export function RubricForm({
  items,
  onChange,
  readOnly = false,
  title = 'Bảng chấm điểm theo Rubric',
}: RubricFormProps) {
  const total = computeRubricScore(items);

  const handleScoreChange = (idx: number, raw: string) => {
    const val = Math.max(0, Math.min(10, Number(raw) || 0));
    const next = items.map((it, i) => (i === idx ? { ...it, raw_score: val } : it));
    onChange(next);
  };

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/40 p-4 space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h4>
        <div className="text-sm font-semibold text-indigo-600 dark:text-indigo-400 tabular-nums">
          Tổng quy đổi: {formatScore(total, 2)} / 10
        </div>
      </div>

      <div className="space-y-2.5">
        {items.map((item, idx) => (
          <div
            key={item.criterion_code}
            className="grid grid-cols-1 sm:grid-cols-12 items-center gap-2 rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 px-3 py-2.5"
          >
            <div className="sm:col-span-7 min-w-0">
              <p className="text-sm font-medium text-slate-800 dark:text-slate-100">
                {item.label}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                Trọng số: {Math.round(item.weight * 100)}%
              </p>
            </div>
            <div className="sm:col-span-3 flex items-center gap-2">
              <input
                type="number"
                step="0.1"
                min={0}
                max={10}
                disabled={readOnly}
                value={item.raw_score}
                onChange={(e) => handleScoreChange(idx, e.target.value)}
                aria-label={`Điểm ${item.label}`}
                className="h-9 w-24 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 text-sm font-medium tabular-nums text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 disabled:opacity-60"
              />
              <span className="text-xs text-slate-400">/ 10</span>
            </div>
            <div className="sm:col-span-2 text-right text-xs font-medium text-slate-600 dark:text-slate-300 tabular-nums">
              +{((item.raw_score || 0) * item.weight).toFixed(2)}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
