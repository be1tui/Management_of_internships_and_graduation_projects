import React from 'react';
import { BookOpen, Briefcase, CheckCircle2, Clock, ShieldCheck } from 'lucide-react';
import { formatDateVN } from '../../lib/format';
import { Card, CardContent, CardHeader } from '../ui/card';

interface ParallelRoadmapCardProps {
  internshipDeadline?: string | null;
  thesisDeadline?: string | null;
  internshipApproved?: boolean;
  thesisVerified?: boolean;
  defenseReady?: boolean;
}

export function ParallelRoadmapCard({
  internshipDeadline,
  thesisDeadline,
  internshipApproved,
  thesisVerified,
  defenseReady,
}: ParallelRoadmapCardProps) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Lộ trình 15 tuần — Mô hình Thực tập &amp; ĐATN song song (12 tín chỉ)
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Hai nhánh thực hiện song song không chặn nhau; điểm Thực tập (A1.1) hoàn tất trước cổng{' '}
              <strong>READY</strong> khoảng 1–2 tuần trước lịch bảo vệ ĐATN.
            </p>
          </div>
        </div>
        {defenseReady !== undefined && (
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              defenseReady
                ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                : 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
            }`}
          >
            {defenseReady ? <CheckCircle2 className="h-3 w-3" /> : <Clock className="h-3 w-3" />}
            {defenseReady ? 'Đã qua Cổng READY' : 'Đang hoàn thiện 2 nhánh'}
          </span>
        )}
      </CardHeader>
      <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-3.5 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-semibold text-slate-800 dark:text-slate-100">
              <Briefcase className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
              Nhánh 1: Thực tập tốt nghiệp (60 tiết · 30% HP)
            </span>
            {internshipApproved !== undefined && (
              <span
                className={
                  internshipApproved
                    ? 'text-emerald-600 dark:text-emerald-400 font-medium'
                    : 'text-slate-500'
                }
              >
                {internshipApproved ? 'Đã duyệt A1.1' : 'Song song'}
              </span>
            )}
          </div>
          <ol className="list-decimal list-inside space-y-1 text-slate-600 dark:text-slate-300">
            <li>Chọn đơn vị thực tập (Đối tác liên kết hoặc DN tự tìm).</li>
            <li>Thực tập tại cơ sở &amp; ghi nhận nhật ký, minh chứng công việc.</li>
            <li>Nộp báo cáo Thực tập + phiếu đánh giá cơ sở <strong>A1.1</strong> (10 chỉ báo).</li>
            <li>Khoa đối chiếu hồ sơ &amp; phê duyệt điểm Thực tập (<strong>APPROVED</strong>).</li>
          </ol>
          {internshipDeadline && (
            <p className="text-[11px] font-medium text-amber-700 dark:text-amber-300 tabular-nums">
              Hạn hoàn tất hồ sơ Thực tập: {formatDateVN(internshipDeadline)}
            </p>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-3.5 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-semibold text-slate-800 dark:text-slate-100">
              <BookOpen className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
              Nhánh 2: Đồ án tốt nghiệp (120 tiết · 70% HP)
            </span>
            {thesisVerified !== undefined && (
              <span
                className={
                  thesisVerified
                    ? 'text-emerald-600 dark:text-emerald-400 font-medium'
                    : 'text-slate-500'
                }
              >
                {thesisVerified ? 'Đã xác minh ĐATN' : 'Tuần 5–15'}
              </span>
            )}
          </div>
          <ul className="space-y-1 text-slate-600 dark:text-slate-300">
            <li>
              <strong>Tuần 5–6:</strong> Đăng ký &amp; duyệt Đề cương chi tiết (2 cấp GVHD → Khoa).
            </li>
            <li>
              <strong>Tuần 7–8:</strong> Phân tích nghiệp vụ &amp; Thiết kế kiến trúc hệ thống.
            </li>
            <li>
              <strong>Tuần 9–13:</strong> Cài đặt, triển khai, kiểm thử (Báo cáo tuần + GitHub).
            </li>
            <li>
              <strong>Tuần 14:</strong> Nộp cuối kỳ (PDF + Slide) → GVHD <strong>A1.2</strong> (20%) + GVPB <strong>A2.1</strong> (10%) → <strong>Cổng READY</strong>.
            </li>
            <li>
              <strong>Tuần 15:</strong> Bảo vệ trước Hội đồng <strong>A2.2</strong> (40%).
            </li>
          </ul>
          {thesisDeadline && (
            <p className="text-[11px] font-medium text-indigo-700 dark:text-indigo-300 tabular-nums">
              Hạn nộp ĐATN cuối kỳ: {formatDateVN(thesisDeadline)}
            </p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
