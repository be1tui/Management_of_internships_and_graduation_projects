import React, { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react';
import {
  thesesApi,
  type AutoAssignMode,
  type AutoAssignPreviewResponse,
  type FacultyEnrollmentRow,
  type GpaTierCode,
} from '../../features/theses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatGpa } from '../../lib/business-rules';
import { useToast } from '../../hooks/use-toast';
import { Button } from '../../components/ui/button';
import { FormField, Input } from '../../components/ui/input';

export const TIER_BADGE_STYLE: Record<GpaTierCode, string> = {
  EXCELLENT: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300',
  GOOD: 'bg-indigo-100 text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300',
  FAIR: 'bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300',
  AVERAGE: 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300',
  WEAK: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
  UNKNOWN: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
};

export const TIER_LABEL: Record<GpaTierCode, string> = {
  EXCELLENT: 'Xuất sắc',
  GOOD: 'Giỏi',
  FAIR: 'Khá',
  AVERAGE: 'Trung bình',
  WEAK: 'Yếu',
  UNKNOWN: 'Chưa cập nhật',
};

export function TierPill({ tier, label }: { tier?: GpaTierCode; label?: string }) {
  const code = tier ?? 'UNKNOWN';
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${TIER_BADGE_STYLE[code]}`}
    >
      {label ?? TIER_LABEL[code]}
    </span>
  );
}

export function AiSparkleIcon({ className = 'h-6 w-6' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <rect width="36" height="36" rx="10" className="fill-indigo-600 dark:fill-indigo-500" />
      <circle
        cx="18"
        cy="18"
        r="13"
        stroke="white"
        strokeOpacity="0.25"
        strokeDasharray="3 3"
        strokeWidth="1.2"
      />
      <path
        d="M18 8.5L20.4 15.6L27.5 18L20.4 20.4L18 27.5L15.6 20.4L8.5 18L15.6 15.6L18 8.5Z"
        fill="white"
      />
      <circle cx="26.5" cy="9.5" r="2" fill="#FDE047" />
    </svg>
  );
}

export interface OfferingOption {
  id: string;
  label: string;
  faculty_id: string;
}

interface AdvisorAutoAssignDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  offerings: OfferingOption[];
  activeOfferingFilter: string;
  allEnrollments: FacultyEnrollmentRow[];
  onCommitted: (assignedEnrollmentIds: string[]) => void;
}

type AiTab = 1 | 2 | 3;

export function AdvisorAutoAssignDrawer({
  open,
  onOpenChange,
  offerings,
  activeOfferingFilter,
  allEnrollments,
  onCommitted,
}: AdvisorAutoAssignDrawerProps) {
  const { toast } = useToast();

  const [tab, setTab] = useState<AiTab>(1);
  const [autoOfferingId, setAutoOfferingId] = useState<string>('');
  const [maxPerAdvisor, setMaxPerAdvisor] = useState<number>(10);
  const [autoMode, setAutoMode] = useState<AutoAssignMode>('UNASSIGNED_ONLY');
  const [excludedAdvisorIds, setExcludedAdvisorIds] = useState<string[]>([]);
  const [previewData, setPreviewData] = useState<AutoAssignPreviewResponse | null>(null);
  const [previewOverrides, setPreviewOverrides] = useState<Record<string, string>>({});
  const [commitReason, setCommitReason] = useState<string>(
    'Khoa phân công GVHD tự động theo GPA, CV và hồ sơ',
  );

  // Sync offering when opening drawer
  useEffect(() => {
    if (!open) return;
    const preferred =
      activeOfferingFilter !== 'ALL' ? activeOfferingFilter : (offerings[0]?.id ?? '');
    if (preferred && preferred !== autoOfferingId) {
      setAutoOfferingId(preferred);
      setExcludedAdvisorIds([]);
      setPreviewData(null);
      setPreviewOverrides({});
    }
    setTab(1);
  }, [open, activeOfferingFilter, offerings]);

  const { data: autoOfferingAdvisors = [] } = useQuery({
    queryKey: ['thesis-advisors', 'auto', autoOfferingId],
    queryFn: () => thesesApi.listAdvisors(autoOfferingId),
    enabled: open && Boolean(autoOfferingId),
  });

  // Live capacity meter calculation for Tab 1
  const liveCapacity = useMemo(() => {
    const offeringEnrollments = allEnrollments.filter((e) => e.offering_id === autoOfferingId);
    const targetCount = offeringEnrollments.filter((e) =>
      autoMode === 'UNASSIGNED_ONLY' ? !e.assigned_advisor_id : !e.assignment_id,
    ).length;

    let activeAdvisorsCount = 0;
    let availableSlots = 0;
    for (const adv of autoOfferingAdvisors) {
      if (excludedAdvisorIds.includes(adv.user_id)) continue;
      activeAdvisorsCount += 1;
      const inOfferingFixed = offeringEnrollments.filter(
        (e) =>
          e.assigned_advisor_id === adv.user_id &&
          (autoMode === 'UNASSIGNED_ONLY' ? true : Boolean(e.assignment_id)),
      ).length;
      const otherOfferings = Math.max(
        0,
        (adv.current_supervisions ?? 0) - (adv.offering_supervisions ?? 0),
      );
      const effCap =
        adv.max_supervisions !== null && adv.max_supervisions !== undefined
          ? Math.min(maxPerAdvisor, Math.max(0, adv.max_supervisions - otherOfferings))
          : maxPerAdvisor;
      availableSlots += Math.max(0, effCap - inOfferingFixed);
    }

    return {
      targetCount,
      activeAdvisorsCount,
      availableSlots,
      enough: availableSlots >= targetCount,
    };
  }, [allEnrollments, autoOfferingId, autoMode, autoOfferingAdvisors, excludedAdvisorIds, maxPerAdvisor]);

  const previewAutoMutation = useMutation({
    mutationFn: () => {
      if (!autoOfferingId) {
        throw new Error('Vui lòng chọn đợt học phần.');
      }
      if (!Number.isInteger(maxPerAdvisor) || maxPerAdvisor < 1 || maxPerAdvisor > 100) {
        throw new Error('Số SV tối đa / 1 GVHD phải là số nguyên từ 1 đến 100.');
      }
      return thesesApi.previewAutoAssign({
        offering_id: autoOfferingId,
        max_students_per_advisor: maxPerAdvisor,
        mode: autoMode,
        excluded_advisor_ids: excludedAdvisorIds,
      });
    },
    onSuccess: (data) => {
      setPreviewData(data);
      const initialMap: Record<string, string> = {};
      for (const p of data.proposals) {
        initialMap[p.enrollment_id] = p.advisor_id;
      }
      setPreviewOverrides(initialMap);
      setTab(2);
    },
    onError: (err) => {
      toast({
        title: 'Không thể chạy AI phân công tự động',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const commitAutoMutation = useMutation({
    mutationFn: () => {
      if (!previewData) throw new Error('Không có dữ liệu xem trước.');
      return thesesApi.commitAutoAssign({
        offering_id: previewData.offering_id,
        max_students_per_advisor: previewData.max_students_per_advisor,
        mode: previewData.mode,
        excluded_advisor_ids: previewData.excluded_advisor_ids,
        assignments: previewData.proposals.map((p) => ({
          enrollment_id: p.enrollment_id,
          advisor_id: previewOverrides[p.enrollment_id] ?? p.advisor_id,
        })),
        reason: commitReason.trim() || 'Khoa phân công GVHD tự động theo GPA, CV và hồ sơ',
      });
    },
    onSuccess: (res) => {
      const assignedIds = previewData?.proposals.map((p) => p.enrollment_id) ?? [];
      toast({
        title: `Đã áp dụng phân công GVHD cho ${res.updated_count} sinh viên`,
        description: 'Hệ thống đã lưu danh sách, ghi nhật ký kiểm toán và gửi thông báo.',
        variant: 'success',
      });
      setPreviewData(null);
      setPreviewOverrides({});
      onOpenChange(false);
      onCommitted(assignedIds);
    },
    onError: (err) => {
      toast({
        title: 'Không thể lưu phân công tự động',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  // Live recomputed advisor distribution inside Tab 2 & 3
  const livePreviewAdvisors = useMemo(() => {
    if (!previewData) return [];
    const baseMap = new Map(
      previewData.advisor_summaries.map((a) => [
        a.advisor_id,
        {
          ...a,
          assigned_new_count: 0,
          total_in_offering: a.existing_count,
          tier_counts: { ...a.tier_counts },
        },
      ]),
    );
    for (const p of previewData.proposals) {
      const orig = baseMap.get(p.advisor_id);
      if (orig) {
        orig.tier_counts[p.gpa_tier] = Math.max(0, orig.tier_counts[p.gpa_tier] - 1);
      }
    }
    for (const p of previewData.proposals) {
      const targetId = previewOverrides[p.enrollment_id] ?? p.advisor_id;
      const target = baseMap.get(targetId);
      if (target) {
        target.assigned_new_count += 1;
        target.total_in_offering += 1;
        target.tier_counts[p.gpa_tier] += 1;
      }
    }
    return Array.from(baseMap.values());
  }, [previewData, previewOverrides]);

  const hasOverCapacityOverride = livePreviewAdvisors.some(
    (a) => !a.excluded && a.total_in_offering > a.effective_cap,
  );

  const manualOverrideCount = useMemo(() => {
    if (!previewData) return 0;
    return previewData.proposals.filter(
      (p) => (previewOverrides[p.enrollment_id] ?? p.advisor_id) !== p.advisor_id,
    ).length;
  }, [previewData, previewOverrides]);

  const activeNotifiedAdvisorsCount = useMemo(() => {
    return livePreviewAdvisors.filter((a) => !a.excluded && a.assigned_new_count > 0).length;
  }, [livePreviewAdvisors]);

  const canEnterTab2 = Boolean(previewData);
  const canEnterTab3 = Boolean(
    previewData && previewData.proposals.length > 0 && !hasOverCapacityOverride,
  );

  const toggleExcludedAdvisor = (advisorId: string) => {
    setExcludedAdvisorIds((prev) =>
      prev.includes(advisorId) ? prev.filter((id) => id !== advisorId) : [...prev, advisorId],
    );
  };

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(nextOpen) => {
        if (!commitAutoMutation.isPending) onOpenChange(nextOpen);
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50 backdrop-blur-[2px]" />
        <Dialog.Content className="fixed right-0 top-0 z-50 flex h-full w-[95vw] max-w-4xl flex-col border-l border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl focus:outline-none">
          {/* Header + 3-Tab Strip */}
          <div className="border-b border-slate-200 dark:border-slate-800 px-5 py-4 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <AiSparkleIcon className="h-9 w-9 shrink-0" />
                <div>
                  <Dialog.Title className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    AI Studio · Phân công GVHD tự động
                  </Dialog.Title>
                  <Dialog.Description className="text-xs text-slate-500 dark:text-slate-400">
                    Đọc GPA chính thức, CV (PDF/DOCX) và hồ sơ sinh viên để chia đều từng nhóm học lực &amp; khớp chuyên môn.
                  </Dialog.Description>
                </div>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Đóng AI Studio"
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>

            <div className="grid grid-cols-3 gap-2" role="tablist" aria-label="Các bước AI phân công">
              <button
                type="button"
                role="tab"
                aria-selected={tab === 1}
                onClick={() => setTab(1)}
                className={`rounded-lg border px-3 py-2 text-left text-xs font-semibold transition-colors cursor-pointer ${
                  tab === 1
                    ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:border-indigo-500 dark:bg-indigo-950/60 dark:text-indigo-200'
                    : 'border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60'
                }`}
              >
                ① Cấu hình &amp; GV tham gia
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === 2}
                disabled={!canEnterTab2}
                onClick={() => canEnterTab2 && setTab(2)}
                className={`rounded-lg border px-3 py-2 text-left text-xs font-semibold transition-colors ${
                  !canEnterTab2
                    ? 'border-slate-200 dark:border-slate-800 text-slate-400 opacity-60 cursor-not-allowed'
                    : tab === 2
                      ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:border-indigo-500 dark:bg-indigo-950/60 dark:text-indigo-200 cursor-pointer'
                      : 'border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60 cursor-pointer'
                }`}
              >
                ② Xem trước &amp; Tinh chỉnh
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === 3}
                disabled={!canEnterTab3}
                onClick={() => canEnterTab3 && setTab(3)}
                className={`rounded-lg border px-3 py-2 text-left text-xs font-semibold transition-colors ${
                  !canEnterTab3
                    ? 'border-slate-200 dark:border-slate-800 text-slate-400 opacity-60 cursor-not-allowed'
                    : tab === 3
                      ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:border-indigo-500 dark:bg-indigo-950/60 dark:text-indigo-200 cursor-pointer'
                      : 'border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60 cursor-pointer'
                }`}
              >
                ③ Xác nhận &amp; Thông báo
              </button>
            </div>
          </div>

          {/* Body */}
          <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
            {/* TAB 1 */}
            {tab === 1 && (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 dark:bg-indigo-950/50 px-2.5 py-1 font-medium text-indigo-700 dark:text-indigo-300">
                    <Sparkles className="h-3 w-3" />
                    GPA chính thức (Phân tầng đều)
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 dark:bg-emerald-950/50 px-2.5 py-1 font-medium text-emerald-700 dark:text-emerald-300">
                    Đọc CV PDF/DOCX
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-sky-50 dark:bg-sky-950/50 px-2.5 py-1 font-medium text-sky-700 dark:text-sky-300">
                    Khớp chuyên môn GVHD
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-4 space-y-3">
                    <FormField label="Đợt học phần áp dụng" required>
                      <select
                        value={autoOfferingId}
                        onChange={(e) => {
                          setAutoOfferingId(e.target.value);
                          setExcludedAdvisorIds([]);
                          setPreviewData(null);
                        }}
                        className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs font-medium"
                      >
                        <option value="">-- Chọn đợt học phần --</option>
                        {offerings.map((o) => (
                          <option key={o.id} value={o.id}>
                            {o.label}
                          </option>
                        ))}
                      </select>
                    </FormField>

                    <div className="space-y-2 pt-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-800 dark:text-slate-100">
                          Số SV tối đa / 1 GVHD
                        </span>
                        <Input
                          type="number"
                          min={1}
                          max={100}
                          value={maxPerAdvisor}
                          onChange={(e) => {
                            const val = Math.max(1, Math.min(100, Number(e.target.value) || 1));
                            setMaxPerAdvisor(val);
                          }}
                          className="w-20 h-8 text-center font-semibold tabular-nums"
                        />
                      </div>
                      <input
                        type="range"
                        min={1}
                        max={30}
                        value={Math.min(30, maxPerAdvisor)}
                        onChange={(e) => setMaxPerAdvisor(Number(e.target.value))}
                        className="w-full accent-indigo-600 cursor-pointer"
                      />
                    </div>

                    <div
                      className={`rounded-lg border px-3 py-2 flex items-center justify-between gap-2 ${
                        liveCapacity.enough
                          ? 'border-emerald-200 bg-emerald-50/70 text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300'
                          : 'border-amber-300 bg-amber-50/80 text-amber-800 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-300'
                      }`}
                    >
                      <span>Sức chứa dự kiến:</span>
                      <span className="font-semibold tabular-nums">
                        {liveCapacity.targetCount} SV cần chia / {liveCapacity.availableSlots} slot trống ({liveCapacity.activeAdvisorsCount} GV)
                      </span>
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-4 space-y-2.5">
                    <p className="font-semibold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                      <SlidersHorizontal className="h-3.5 w-3.5 text-indigo-500" />
                      Phạm vi phân công
                    </p>
                    <label
                      className={`flex items-start gap-2.5 rounded-lg border p-3 cursor-pointer transition-colors ${
                        autoMode === 'UNASSIGNED_ONLY'
                          ? 'border-indigo-500 bg-white dark:bg-slate-900'
                          : 'border-slate-200 dark:border-slate-800 bg-white/60 dark:bg-slate-900/40'
                      }`}
                    >
                      <input
                        type="radio"
                        name="autoMode"
                        checked={autoMode === 'UNASSIGNED_ONLY'}
                        onChange={() => setAutoMode('UNASSIGNED_ONLY')}
                        className="mt-0.5"
                      />
                      <div>
                        <p className="font-semibold text-slate-900 dark:text-slate-100">
                          Chỉ phân công SV chưa có GVHD
                        </p>
                        <p className="text-slate-500 mt-0.5">
                          Giữ nguyên các SV đã phân công thủ công và tính bù tải để các GVHD đều nhau.
                        </p>
                      </div>
                    </label>

                    <label
                      className={`flex items-start gap-2.5 rounded-lg border p-3 cursor-pointer transition-colors ${
                        autoMode === 'REBALANCE_WITHOUT_ASSIGNMENT'
                          ? 'border-indigo-500 bg-white dark:bg-slate-900'
                          : 'border-slate-200 dark:border-slate-800 bg-white/60 dark:bg-slate-900/40'
                      }`}
                    >
                      <input
                        type="radio"
                        name="autoMode"
                        checked={autoMode === 'REBALANCE_WITHOUT_ASSIGNMENT'}
                        onChange={() => setAutoMode('REBALANCE_WITHOUT_ASSIGNMENT')}
                        className="mt-0.5"
                      />
                      <div>
                        <p className="font-semibold text-slate-900 dark:text-slate-100">
                          Chia lại toàn bộ SV chưa duyệt đề tài
                        </p>
                        <p className="text-slate-500 mt-0.5">
                          Khóa các SV đã có đề tài ĐATN chính thức; phân bổ lại phần còn lại cho đều nhất.
                        </p>
                      </div>
                    </label>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800 dark:text-slate-100">
                      Giảng viên hướng dẫn tham gia đợt ({autoOfferingAdvisors.length - excludedAdvisorIds.length}/
                      {autoOfferingAdvisors.length} GVHD)
                    </span>
                    <div className="flex gap-3">
                      <button
                        type="button"
                        className="text-indigo-600 hover:underline dark:text-indigo-400 cursor-pointer"
                        onClick={() => setExcludedAdvisorIds([])}
                      >
                        Chọn tất cả
                      </button>
                      <button
                        type="button"
                        className="text-slate-500 hover:underline cursor-pointer"
                        onClick={() =>
                          setExcludedAdvisorIds(autoOfferingAdvisors.map((a) => a.user_id))
                        }
                      >
                        Bỏ chọn tất cả
                      </button>
                    </div>
                  </div>

                  {autoOfferingAdvisors.length === 0 ? (
                    <p className="text-amber-600">
                      Chưa có GVHD nào thuộc Khoa của đợt học phần này.
                    </p>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {autoOfferingAdvisors.map((adv) => {
                        const included = !excludedAdvisorIds.includes(adv.user_id);
                        const otherOfferings = Math.max(
                          0,
                          (adv.current_supervisions ?? 0) - (adv.offering_supervisions ?? 0),
                        );
                        const effCap =
                          adv.max_supervisions !== null && adv.max_supervisions !== undefined
                            ? Math.min(maxPerAdvisor, Math.max(0, adv.max_supervisions - otherOfferings))
                            : maxPerAdvisor;
                        return (
                          <label
                            key={adv.user_id}
                            className={`flex items-center justify-between gap-2 rounded-lg border p-2.5 cursor-pointer transition-colors ${
                              included
                                ? 'border-indigo-300 bg-white text-slate-900 dark:border-indigo-800 dark:bg-slate-900 dark:text-slate-100'
                                : 'border-slate-200 bg-slate-100 text-slate-400 line-through dark:border-slate-800 dark:bg-slate-900/40'
                            }`}
                          >
                            <div className="flex items-center gap-2 min-w-0">
                              <input
                                type="checkbox"
                                checked={included}
                                onChange={() => toggleExcludedAdvisor(adv.user_id)}
                                className="h-3.5 w-3.5 rounded shrink-0"
                              />
                              <div className="min-w-0">
                                <p className="font-semibold truncate">
                                  {adv.title ? `${adv.title} ` : ''}
                                  {adv.full_name}
                                </p>
                                <p className="text-[11px] text-slate-500 truncate">
                                  {adv.expertise || 'Chưa cập nhật chuyên môn'}
                                </p>
                              </div>
                            </div>
                            <span className="text-[11px] text-slate-500 tabular-nums shrink-0">
                              {adv.offering_supervisions ?? 0} / {effCap}
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* TAB 2 */}
            {tab === 2 && previewData && (
              <div className="space-y-5">
                {previewData.unassigned.length > 0 && (
                  <div className="rounded-xl border border-amber-300 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 p-3.5 space-y-1.5 text-amber-900 dark:text-amber-200">
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-semibold flex items-center gap-1.5">
                        <AlertTriangle className="h-4 w-4 shrink-0" />
                        Còn {previewData.unassigned.length} sinh viên chưa đủ chỉ tiêu:
                      </p>
                      <Button size="sm" variant="outline" onClick={() => setTab(1)}>
                        Tăng trần ở Tab ①
                      </Button>
                    </div>
                    <p>
                      {previewData.unassigned
                        .map((u) => `${u.student_name} (${u.student_code} - ${u.gpa_tier_label})`)
                        .join(', ')}
                    </p>
                  </div>
                )}

                {hasOverCapacityOverride && (
                  <div className="rounded-xl border border-rose-300 dark:border-rose-800 bg-rose-50/80 dark:bg-rose-950/30 p-3 text-rose-700 dark:text-rose-300 font-medium">
                    Có giảng viên vượt quá trần hiệu lực sau khi bạn chỉnh tay. Vui lòng cân đối lại trước khi sang Tab ③.
                  </div>
                )}

                {/* Balance Matrix with Stacked Bars */}
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/40 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      Ma trận cân bằng học lực theo từng GVHD
                    </h3>
                    <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" /> Xuất sắc
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" /> Giỏi
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-sm bg-sky-500" /> Khá
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-sm bg-slate-400" /> TB / Yếu / N/A
                      </span>
                    </div>
                  </div>

                  <div className="space-y-2.5">
                    {livePreviewAdvisors.map((a) => {
                      const total = a.total_in_offering;
                      const otherCnt =
                        a.tier_counts.AVERAGE + a.tier_counts.WEAK + a.tier_counts.UNKNOWN;
                      const denom = Math.max(total, 1);
                      const over = !a.excluded && total > a.effective_cap;
                      return (
                        <div
                          key={a.advisor_id}
                          className={`space-y-1 ${a.excluded ? 'opacity-50' : ''}`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-slate-900 dark:text-slate-100">
                              {a.title ? `${a.title} ` : ''}
                              {a.full_name}{' '}
                              <span className="font-normal text-indigo-600 dark:text-indigo-400">
                                (+{a.assigned_new_count} mới)
                              </span>
                            </span>
                            <span
                              className={`tabular-nums font-medium ${
                                over
                                  ? 'text-rose-600 dark:text-rose-400 font-bold'
                                  : 'text-slate-600 dark:text-slate-300'
                              }`}
                            >
                              Tổng {total}/{a.effective_cap} · XS:{a.tier_counts.EXCELLENT} | G:
                              {a.tier_counts.GOOD} | K:{a.tier_counts.FAIR} | Khác:{otherCnt}
                            </span>
                          </div>
                          <div className="h-2.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden flex">
                            <div
                              className="bg-emerald-500 transition-all"
                              style={{ width: `${(a.tier_counts.EXCELLENT / denom) * 100}%` }}
                            />
                            <div
                              className="bg-indigo-500 transition-all"
                              style={{ width: `${(a.tier_counts.GOOD / denom) * 100}%` }}
                            />
                            <div
                              className="bg-sky-500 transition-all"
                              style={{ width: `${(a.tier_counts.FAIR / denom) * 100}%` }}
                            />
                            <div
                              className="bg-slate-400 transition-all"
                              style={{ width: `${(otherCnt / denom) * 100}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Proposals Table */}
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Chi tiết đề xuất từng sinh viên ({previewData.proposals.length} SV)
                  </h3>
                  {previewData.proposals.length === 0 ? (
                    <p className="rounded-lg border border-slate-200 dark:border-slate-800 p-4 text-center text-slate-500">
                      Không có sinh viên nào cần phân công trong đợt và phạm vi đã chọn.
                    </p>
                  ) : (
                    <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                      <table className="w-full text-left border-collapse">
                        <thead className="bg-slate-50 dark:bg-slate-800/70 text-[11px] uppercase text-slate-500">
                          <tr>
                            <th className="px-3 py-2">Sinh viên</th>
                            <th className="px-3 py-2">GPA / Học lực</th>
                            <th className="px-3 py-2">CV &amp; Từ khóa</th>
                            <th className="px-3 py-2">GVHD đề xuất (chỉnh tay)</th>
                            <th className="px-3 py-2">Lý do AI phân bổ</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                          {previewData.proposals.map((p) => {
                            const selectedAdvId = previewOverrides[p.enrollment_id] ?? p.advisor_id;
                            return (
                              <tr key={p.enrollment_id}>
                                <td className="px-3 py-2.5 align-top">
                                  <p className="font-semibold text-slate-900 dark:text-slate-100">
                                    {p.student_name}
                                  </p>
                                  <p className="text-slate-500">
                                    {p.student_code} {p.class_code ? `· ${p.class_code}` : ''}
                                  </p>
                                </td>
                                <td className="px-3 py-2.5 align-top space-y-1">
                                  <div className="font-semibold tabular-nums">
                                    {formatGpa(p.gpa)}
                                  </div>
                                  <TierPill tier={p.gpa_tier} label={p.gpa_tier_label} />
                                </td>
                                <td className="px-3 py-2.5 align-top max-w-[200px] space-y-1">
                                  <span
                                    className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                      p.cv_status === 'READ'
                                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                                        : p.cv_status === 'UNREADABLE'
                                          ? 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                                          : 'bg-slate-100 text-slate-500 dark:bg-slate-800'
                                    }`}
                                  >
                                    {p.cv_status === 'READ'
                                      ? 'Đã đọc CV'
                                      : p.cv_status === 'UNREADABLE'
                                        ? 'CV không đọc được'
                                        : 'Chưa nộp CV'}
                                  </span>
                                  {p.extracted_keywords.length > 0 && (
                                    <div className="flex flex-wrap gap-1">
                                      {p.extracted_keywords.slice(0, 4).map((kw) => (
                                        <span
                                          key={kw}
                                          className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-700 dark:text-slate-300"
                                        >
                                          {kw}
                                        </span>
                                      ))}
                                    </div>
                                  )}
                                </td>
                                <td className="px-3 py-2.5 align-top min-w-[185px]">
                                  <select
                                    value={selectedAdvId}
                                    onChange={(e) =>
                                      setPreviewOverrides((prev) => ({
                                        ...prev,
                                        [p.enrollment_id]: e.target.value,
                                      }))
                                    }
                                    className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-xs"
                                  >
                                    {previewData.advisor_summaries
                                      .filter((a) => !a.excluded)
                                      .map((a) => (
                                        <option key={a.advisor_id} value={a.advisor_id}>
                                          {a.title ? `${a.title} ` : ''}
                                          {a.full_name}
                                        </option>
                                      ))}
                                  </select>
                                </td>
                                <td className="px-3 py-2.5 align-top text-slate-600 dark:text-slate-300 max-w-[230px]">
                                  {p.reason}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* TAB 3 */}
            {tab === 3 && previewData && (
              <div className="space-y-5">
                <div className="rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50/70 dark:bg-emerald-950/30 p-4 space-y-1.5">
                  <p className="text-sm font-semibold text-emerald-800 dark:text-emerald-300">
                    Sẵn sàng áp dụng phân công GVHD cho {previewData.proposals.length} sinh viên
                  </p>
                  <p className="text-slate-600 dark:text-slate-300">
                    Hệ thống sẽ cập nhật danh sách sinh viên đợt <strong>{previewData.offering_name}</strong>, đồng bộ đề xuất đề tài chưa duyệt, ghi Audit Log và gửi thông báo tới GVHD cùng sinh viên.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5">
                    <p className="text-slate-500">Sinh viên phân công</p>
                    <p className="mt-1 text-lg font-bold tabular-nums">
                      {previewData.proposals.length} SV
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5">
                    <p className="text-slate-500">Điều chỉnh tay bởi Khoa</p>
                    <p className="mt-1 text-lg font-bold tabular-nums">{manualOverrideCount} SV</p>
                  </div>
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5">
                    <p className="text-slate-500">GVHD nhận sinh viên</p>
                    <p className="mt-1 text-lg font-bold tabular-nums">
                      {activeNotifiedAdvisorsCount} GV
                    </p>
                  </div>
                </div>

                <FormField label="Lý do lưu nhật ký Audit" required>
                  <Input
                    value={commitReason}
                    onChange={(e) => setCommitReason(e.target.value)}
                    placeholder="Ví dụ: Phân công GVHD tự động đầu học kỳ"
                  />
                </FormField>
              </div>
            )}
          </div>

          {/* Sticky Footer per Tab */}
          <div className="border-t border-slate-200 dark:border-slate-800 px-5 py-3.5 flex flex-wrap items-center justify-between gap-2 bg-white dark:bg-slate-900">
            {tab === 1 && (
              <>
                <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                  Đóng
                </Button>
                <Button
                  type="button"
                  disabled={!autoOfferingId || liveCapacity.activeAdvisorsCount === 0}
                  loading={previewAutoMutation.isPending}
                  onClick={() => previewAutoMutation.mutate()}
                >
                  <Sparkles className="h-4 w-4" />
                  Chạy AI phân tích &amp; Xem trước
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </>
            )}

            {tab === 2 && (
              <>
                <div className="flex items-center gap-2">
                  <Button type="button" variant="outline" onClick={() => setTab(1)}>
                    <ArrowLeft className="h-4 w-4" />
                    Cấu hình
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    loading={previewAutoMutation.isPending}
                    onClick={() => previewAutoMutation.mutate()}
                  >
                    Chạy lại phân tích
                  </Button>
                </div>
                <Button
                  type="button"
                  disabled={!canEnterTab3}
                  onClick={() => setTab(3)}
                >
                  Tiếp tục tới Xác nhận
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </>
            )}

            {tab === 3 && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  disabled={commitAutoMutation.isPending}
                  onClick={() => setTab(2)}
                >
                  <ArrowLeft className="h-4 w-4" />
                  Xem lại tinh chỉnh
                </Button>
                <Button
                  type="button"
                  disabled={commitReason.trim().length < 3 || hasOverCapacityOverride}
                  loading={commitAutoMutation.isPending}
                  onClick={() => commitAutoMutation.mutate()}
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Xác nhận áp dụng phân công ({previewData?.proposals.length ?? 0} SV)
                </Button>
              </>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
