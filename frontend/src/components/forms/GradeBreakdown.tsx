import React from 'react';
import { formatScore } from '../../lib/format';
import type { FinalGrade } from '../../types';
import { StatusBadge } from '../common/StatusBadge';
import { Card, CardContent, CardHeader } from '../ui/card';

export function GradeBreakdown({ grade }: { grade: FinalGrade | null }) {
  if (!grade) {
    return (
      <Card>
        <CardHeader>
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Tổng hợp điểm học phần tích hợp (12 tín chỉ)
          </h3>
          <StatusBadge status="INCOMPLETE" />
        </CardHeader>
        <CardContent>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Chưa có dữ liệu điểm cho đợt học phần hiện tại.
          </p>
        </CardContent>
      </Card>
    );
  }

  const wTt = Math.round((grade.policy_snapshot.weight_tt ?? 0.4) * 100);
  const wDatn = Math.round((grade.policy_snapshot.weight_datn ?? 0.6) * 100);
  const wAdv = Math.round((grade.policy_snapshot.advisor_weight ?? 0.4) * 100);
  const wCou = Math.round((grade.policy_snapshot.council_weight ?? 0.6) * 100);

  return (
    <Card>
      <CardHeader>
        <div>
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Bảng điểm học phần tích hợp (12 tín chỉ)
          </h3>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            Phiên bản #{grade.version} · Chính sách v{grade.policy_version} · Công thức: ĐATN = {wAdv}% GVHD + {wCou}% HĐ; Tổng kết = {wTt}% TT + {wDatn}% ĐATN
          </p>
        </div>
        <StatusBadge status={grade.grade_status} />
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">Thực tập ({wTt}% · 4 TC)</p>
            <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatScore(grade.tt_score)}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">GV hướng dẫn ({wAdv}%)</p>
            <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatScore(grade.advisor_score)}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">Hội đồng BV ({wCou}%)</p>
            <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatScore(grade.council_score)}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">Điểm ĐATN ({wDatn}% · 8 TC)</p>
            <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatScore(grade.datn_score)}
            </p>
          </div>
          <div className="rounded-lg border border-indigo-200 dark:border-indigo-900/70 bg-indigo-50/70 dark:bg-indigo-950/40 p-3">
            <p className="text-xs font-medium text-indigo-700 dark:text-indigo-300">
              Tổng kết hiển thị
            </p>
            <p
              className={`mt-1 text-indigo-700 dark:text-indigo-300 ${
                grade.final_display_score === null
                  ? 'text-base font-semibold leading-snug'
                  : 'text-2xl font-bold tabular-nums'
              }`}
            >
              {formatScore(grade.final_display_score)}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-400">
              {grade.final_display_score === null
                ? 'Thiếu điểm thành phần'
                : grade.passed
                  ? `Đạt (ngưỡng ≥ ${grade.policy_snapshot.min_pass_final.toFixed(1)})`
                  : 'Không đạt ngưỡng'}
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
