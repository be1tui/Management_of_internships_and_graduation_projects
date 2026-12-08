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

  const isFourComponent =
    grade.policy_snapshot.formula_mode === 'FOUR_COMPONENT' ||
    grade.reviewer_score != null ||
    grade.a1_score != null ||
    grade.a2_score != null;

  const wTt = Math.round((grade.policy_snapshot.weight_tt ?? (isFourComponent ? 0.3 : 0.4)) * 100);
  const wDatn = Math.round((grade.policy_snapshot.weight_datn ?? (isFourComponent ? 0.7 : 0.6)) * 100);
  const wAdv = Math.round((grade.policy_snapshot.weight_advisor ?? grade.policy_snapshot.advisor_weight ?? 0.2) * 100);
  const wRev = Math.round((grade.policy_snapshot.weight_reviewer ?? 0.1) * 100);
  const wCou = Math.round((grade.policy_snapshot.weight_council ?? grade.policy_snapshot.council_weight ?? 0.4) * 100);

  const rawSnapshot = (grade.policy_snapshot ?? {}) as {
    min_pass_final?: number;
    policy_json?: { min_pass_final?: number };
  };
  const minPassFinal = Number(
    rawSnapshot.min_pass_final ?? rawSnapshot.policy_json?.min_pass_final ?? 5.0,
  );

  return (
    <Card>
      <CardHeader>
        <div>
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Bảng điểm học phần tích hợp (12 tín chỉ)
          </h3>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            Phiên bản #{grade.version} · Chính sách v{grade.policy_version} ·{' '}
            {isFourComponent
              ? `Chuẩn ĐH Vinh: ${wTt}% TT + ${wAdv}% GVHD + ${wRev}% GVPB + ${wCou}% HĐ (A1 = ${formatScore(grade.a1_score)} · A2 = ${formatScore(grade.a2_score)})`
              : `Công thức: ĐATN = ${wAdv}% GVHD + ${wCou}% HĐ; Tổng kết = ${wTt}% TT + ${wDatn}% ĐATN`}
          </p>
        </div>
        <StatusBadge status={grade.grade_status} />
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">A1.1 Thực tập ({wTt}%)</p>
            <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatScore(grade.tt_score)}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">A1.2 GVHD ({wAdv}%)</p>
            <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatScore(grade.advisor_score)}
            </p>
          </div>
          {isFourComponent ? (
            <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
              <p className="text-xs text-slate-500 dark:text-slate-400">A2.1 GVPB ({wRev}%)</p>
              <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
                {formatScore(grade.reviewer_score)}
              </p>
            </div>
          ) : null}
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {isFourComponent ? `A2.2 Hội đồng (${wCou}%)` : `Hội đồng BV (${wCou}%)`}
            </p>
            <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {formatScore(grade.council_score)}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60 p-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {isFourComponent ? 'A1 (50%) / A2 (50%)' : `Điểm ĐATN (${wDatn}% · 8 TC)`}
            </p>
            <p className="mt-1 text-base font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
              {isFourComponent
                ? `${formatScore(grade.a1_score)} / ${formatScore(grade.a2_score)}`
                : formatScore(grade.datn_score)}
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
            {grade.letter_grade && (
              <p className="mt-0.5 text-xs font-semibold text-indigo-700 dark:text-indigo-300 tabular-nums">
                Điểm chữ: {grade.letter_grade} · GPA{' '}
                {grade.gpa_4 != null ? Number(grade.gpa_4).toFixed(1) : '—'}
              </p>
            )}
            <p className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-400">
              {grade.final_display_score === null
                ? 'Thiếu điểm thành phần'
                : grade.passed
                  ? `Đạt (ngưỡng ≥ ${minPassFinal.toFixed(1)})`
                  : 'Không đạt ngưỡng'}
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
