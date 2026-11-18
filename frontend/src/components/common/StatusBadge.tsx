import React from 'react';
import {
  CheckCircle2,
  Clock,
  AlertTriangle,
  XCircle,
  Lock,
  FileText,
  Sparkles,
  ShieldCheck,
} from 'lucide-react';

type Tone = 'success' | 'warning' | 'danger' | 'info' | 'neutral';

interface StatusMeta {
  label: string;
  tone: Tone;
  icon: 'check' | 'clock' | 'warn' | 'x' | 'lock' | 'doc' | 'shield';
}

const STATUS_MAP: Record<string, StatusMeta> = {
  // Partnership & User
  ACTIVE: { label: 'Đang hoạt động', tone: 'success', icon: 'check' },
  INVITED: { label: 'Chờ kích hoạt', tone: 'info', icon: 'clock' },
  VERIFYING: { label: 'Đang xác minh', tone: 'info', icon: 'clock' },
  PENDING: { label: 'Chờ xử lý', tone: 'warning', icon: 'clock' },
  PENDING_REVIEW: { label: 'Chờ khoa duyệt', tone: 'warning', icon: 'clock' },
  DRAFT: { label: 'Bản nháp', tone: 'neutral', icon: 'doc' },
  EXPIRED: { label: 'Hết hạn', tone: 'danger', icon: 'x' },
  SUSPENDED: { label: 'Đình chỉ', tone: 'danger', icon: 'x' },
  LOCKED: { label: 'Đã khóa', tone: 'danger', icon: 'lock' },
  DISABLED: { label: 'Vô hiệu hóa', tone: 'neutral', icon: 'x' },
  TERMINATED: { label: 'Chấm dứt', tone: 'danger', icon: 'x' },

  // Posting & Application
  PUBLISHED: { label: 'Đã công bố', tone: 'success', icon: 'check' },
  CLOSED: { label: 'Đã đóng', tone: 'neutral', icon: 'lock' },
  SUBMITTED: { label: 'Đã nộp', tone: 'info', icon: 'doc' },
  APPLIED: { label: 'Đã ứng tuyển', tone: 'info', icon: 'doc' },
  SCREENING: { label: 'Đang sàng lọc', tone: 'info', icon: 'clock' },
  IN_REVIEW: { label: 'Đang xem xét', tone: 'info', icon: 'clock' },
  INTERVIEW: { label: 'Mời phỏng vấn', tone: 'info', icon: 'clock' },
  RESERVED: { label: 'Giữ chỗ (72h)', tone: 'warning', icon: 'clock' },
  STUDENT_CONFIRMED: { label: 'SV đã xác nhận', tone: 'info', icon: 'check' },
  STUDENT_DECLINED: { label: 'SV từ chối', tone: 'neutral', icon: 'x' },
  CONFIRMED_BY_FACULTY: { label: 'Khoa đã xác nhận', tone: 'success', icon: 'shield' },
  ACCEPTED: { label: 'Chấp nhận', tone: 'success', icon: 'check' },
  REJECTED: { label: 'Từ chối', tone: 'danger', icon: 'x' },
  WITHDRAWN: { label: 'Đã rút', tone: 'neutral', icon: 'x' },
  CHANGES_REQUESTED: { label: 'Yêu cầu chỉnh sửa', tone: 'warning', icon: 'warn' },

  // Placement & Submission
  COMPLETED: { label: 'Hoàn thành', tone: 'success', icon: 'check' },
  TRANSFERRED: { label: 'Đã chuyển nơi', tone: 'neutral', icon: 'doc' },
  CANCELLED: { label: 'Đã hủy', tone: 'danger', icon: 'x' },
  VERIFIED: { label: 'Đã xác minh', tone: 'success', icon: 'shield' },
  GRADED: { label: 'Đã chấm điểm', tone: 'success', icon: 'check' },

  // Thesis & Weekly Report
  ADVISOR_APPROVED: { label: 'GVHD đã duyệt', tone: 'info', icon: 'check' },
  FACULTY_APPROVED: { label: 'Khoa đã phê duyệt', tone: 'success', icon: 'shield' },
  REVISION: { label: 'Cần sửa đề xuất', tone: 'warning', icon: 'warn' },
  APPROVED: { label: 'Đã phê duyệt', tone: 'success', icon: 'check' },
  REVIEWED: { label: 'Đã nhận xét', tone: 'success', icon: 'check' },
  NEEDS_REVISION: { label: 'Yêu cầu sửa', tone: 'warning', icon: 'warn' },
  AVAILABLE: { label: 'Khả dụng', tone: 'info', icon: 'doc' },

  // Defense & Grades
  NOT_READY: { label: 'Chưa đủ điều kiện', tone: 'warning', icon: 'warn' },
  READY: { label: 'Đủ điều kiện', tone: 'success', icon: 'check' },
  SCHEDULED: { label: 'Đã xếp lịch', tone: 'info', icon: 'clock' },
  IN_PROGRESS: { label: 'Đang diễn ra', tone: 'info', icon: 'clock' },
  DEFENDED: { label: 'Đã bảo vệ', tone: 'success', icon: 'check' },
  ABSENT: { label: 'Vắng mặt', tone: 'danger', icon: 'x' },
  ABSENT_EXCUSED: { label: 'Vắng có phép', tone: 'warning', icon: 'warn' },
  ABSENT_UNEXCUSED: { label: 'Vắng không phép', tone: 'danger', icon: 'x' },
  POSTPONED: { label: 'Hoãn lịch', tone: 'warning', icon: 'warn' },
  INCOMPLETE: { label: 'Chưa đủ dữ liệu', tone: 'warning', icon: 'warn' },
  CALCULATED: { label: 'Đã tính điểm', tone: 'info', icon: 'doc' },
  CONFIRMED: { label: 'Đã xác nhận', tone: 'success', icon: 'shield' },
  APPLIED_CHANGE: { label: 'Đã áp dụng', tone: 'success', icon: 'check' },
  ACCEPT: { label: 'Đồng ý bảo vệ', tone: 'success', icon: 'check' },
  REVISION_REQUIRED: { label: 'Cần chỉnh sửa', tone: 'warning', icon: 'warn' },
};

const TONE_CLASSES: Record<Tone, string> = {
  success:
    'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70',
  warning:
    'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70',
  danger:
    'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70',
  info:
    'bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/60 dark:text-indigo-300 dark:border-indigo-800/70',
  neutral:
    'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
};

function StatusIcon({ kind }: { kind: StatusMeta['icon'] }) {
  const cls = 'h-3.5 w-3.5 shrink-0';
  switch (kind) {
    case 'check':
      return <CheckCircle2 className={cls} aria-hidden="true" />;
    case 'clock':
      return <Clock className={cls} aria-hidden="true" />;
    case 'warn':
      return <AlertTriangle className={cls} aria-hidden="true" />;
    case 'x':
      return <XCircle className={cls} aria-hidden="true" />;
    case 'lock':
      return <Lock className={cls} aria-hidden="true" />;
    case 'shield':
      return <ShieldCheck className={cls} aria-hidden="true" />;
    default:
      return <FileText className={cls} aria-hidden="true" />;
  }
}

export function StatusBadge({
  status,
  customLabel,
  toneOverride,
}: {
  status: string;
  customLabel?: string;
  toneOverride?: Tone;
}) {
  const meta = STATUS_MAP[status] ?? {
    label: status,
    tone: 'neutral' as Tone,
    icon: 'doc' as const,
  };
  const tone = toneOverride ?? meta.tone;
  const label = customLabel ?? meta.label;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${TONE_CLASSES[tone]}`}
    >
      <StatusIcon kind={meta.icon} />
      <span>{label}</span>
    </span>
  );
}

export function LateFlagBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-rose-200 dark:border-rose-800/70 bg-rose-50 dark:bg-rose-950/60 px-2 py-0.5 text-xs font-medium text-rose-700 dark:text-rose-300 whitespace-nowrap">
      <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>Trễ hạn</span>
    </span>
  );
}

export function UnverifiedBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-amber-200 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-950/60 px-2 py-0.5 text-xs font-medium text-amber-800 dark:text-amber-300 whitespace-nowrap">
      <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>Chưa xác minh</span>
    </span>
  );
}

export { Sparkles };
