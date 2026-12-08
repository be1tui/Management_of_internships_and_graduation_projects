import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import {
  thesesApi,
  type AutoAssignPreviewResponse,
  type FacultyEnrollmentRow,
  type GpaTierCode,
} from '../../features/theses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatGpa } from '../../lib/business-rules';
import { useToast } from '../../hooks/use-toast';
import { Button } from '../../components/ui/button';
import { FormField, Input } from '../../components/ui/input';
import {
  DEFAULT_MAX_SUPERVISIONS,
  resolveInitialAutoOfferingId,
} from './advisor-view-utils';

export { DEFAULT_MAX_SUPERVISIONS };

export const TIER_BADGE_STYLE: Record<GpaTierCode, string> = {
  EXCELLENT:
    'border-emerald-200 bg-emerald-50/70 text-emerald-700 dark:border-emerald-900/70 dark:bg-emerald-950/40 dark:text-emerald-300',
  GOOD:
    'border-indigo-200 bg-indigo-50/70 text-indigo-700 dark:border-indigo-900/70 dark:bg-indigo-950/40 dark:text-indigo-300',
  FAIR:
    'border-sky-200 bg-sky-50/70 text-sky-700 dark:border-sky-900/70 dark:bg-sky-950/40 dark:text-sky-300',
  AVERAGE:
    'border-amber-200 bg-amber-50/70 text-amber-700 dark:border-amber-900/70 dark:bg-amber-950/40 dark:text-amber-300',
  WEAK:
    'border-rose-200 bg-rose-50/70 text-rose-700 dark:border-rose-900/70 dark:bg-rose-950/40 dark:text-rose-300',
  UNKNOWN:
    'border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300',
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
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${TIER_BADGE_STYLE[code]}`}
    >
      {label ?? TIER_LABEL[code]}
    </span>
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

type DrawerStep = 1 | 2 | 3;

export function AdvisorAutoAssignDrawer({
  open,
  onOpenChange,
  offerings,
  activeOfferingFilter,
  allEnrollments,
  onCommitted,
}: AdvisorAutoAssignDrawerProps) {
  const { toast } = useToast();

  const [tab, setTab] = useState<DrawerStep>(1);
  const [autoOfferingId, setAutoOfferingId] = useState<string>('');
  const [maxPerAdvisor, setMaxPerAdvisor] = useState<number>(DEFAULT_MAX_SUPERVISIONS);
  const [excludedAdvisorIds, setExcludedAdvisorIds] = useState<string[]>([]);
  const [previewData, setPreviewData] = useState<AutoAssignPreviewResponse | null>(null);
  const [previewOverrides, setPreviewOverrides] = useState<Record<string, string>>({});
  const [commitReason, setCommitReason] = useState<string>(
    'Khoa phân công GVHD tự động theo GPA, CV và hồ sơ',
  );

  const wasOpenRef = useRef(false);
  const lastFilterRef = useRef(activeOfferingFilter);

  // Chỉ khởi tạo đợt mặc định khi mở Drawer hoặc khi bộ lọc ngoài trang thay đổi
  useEffect(() => {
    const justOpened = open && !wasOpenRef.current;
    const filterChangedWhileOpen = open && activeOfferingFilter !== lastFilterRef.current;
    wasOpenRef.current = open;
    lastFilterRef.current = activeOfferingFilter;

    if (!open) return;
    if (justOpened) {
      setTab(1);
    }
    const needsFallback = !autoOfferingId && offerings.length > 0;
    if (justOpened || filterChangedWhileOpen || needsFallback) {
      const nextOffering = resolveInitialAutoOfferingId(
        autoOfferingId,
        activeOfferingFilter,
        offerings,
      );
      if (nextOffering !== autoOfferingId) {
        setAutoOfferingId(nextOffering);
        setExcludedAdvisorIds([]);
        setPreviewData(null);
        setPreviewOverrides({});
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, activeOfferingFilter, offerings]);

  const { data: autoOfferingAdvisors = [] } = useQuery({
    queryKey: ['thesis-advisors', 'auto', autoOfferingId],
    queryFn: () => thesesApi.listAdvisors(autoOfferingId),
    enabled: open && Boolean(autoOfferingId),
  });

  // Tính sức chứa trực tiếp cho bước 1 (chỉ phân công SV chưa có GVHD)
  const liveCapacity = useMemo(() => {
    const offeringEnrollments = allEnrollments.filter((e) => e.offering_id === autoOfferingId);
    const targetCount = offeringEnrollments.filter((e) => !e.assigned_advisor_id).length;

    let activeAdvisorsCount = 0;
    let availableSlots = 0;
    for (const adv of autoOfferingAdvisors) {
      if (excludedAdvisorIds.includes(adv.user_id)) continue;
      activeAdvisorsCount += 1;
      const inOfferingFixed = offeringEnrollments.filter(
        (e) => e.assigned_advisor_id === adv.user_id,
      ).length;
      const otherOfferings = Math.max(
        0,
        (adv.current_supervisions ?? 0) - (adv.offering_supervisions ?? 0),
      );
      const staffMax = adv.max_supervisions ?? DEFAULT_MAX_SUPERVISIONS;
      const effCap = Math.min(maxPerAdvisor, Math.max(0, staffMax - otherOfferings));
      availableSlots += Math.max(0, effCap - inOfferingFixed);
    }

    return {
      targetCount,
      activeAdvisorsCount,
      availableSlots,
      enough: availableSlots >= targetCount,
      shortage: Math.max(0, targetCount - availableSlots),
    };
  }, [allEnrollments, autoOfferingId, autoOfferingAdvisors, excludedAdvisorIds, maxPerAdvisor]);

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
        mode: 'UNASSIGNED_ONLY',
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
        title: 'Không thể tính toán phương án phân công',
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

  // Cập nhật lại ma trận phân bổ trực tiếp khi Trưởng khoa chỉnh tay ở bước 2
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

  const clearPreview = () => {
    setPreviewData(null);
    setPreviewOverrides({});
  };

  const toggleExcludedAdvisor = (advisorId: string) => {
    setExcludedAdvisorIds((prev) =>
      prev.includes(advisorId) ? prev.filter((id) => id !== advisorId) : [...prev, advisorId],
    );
    clearPreview();
  };

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(nextOpen) => {
        if (!commitAutoMutation.isPending) onOpenChange(nextOpen);
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/40 backdrop-blur-[1px]" />
        <Dialog.Content className="fixed right-0 top-0 z-50 flex h-full w-[95vw] max-w-4xl flex-col border-l border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl focus:outline-none">
          {/* Header + Classic Enterprise Underline Tabs */}
          <div className="border-b border-slate-200 dark:border-slate-800 px-6 pt-5 pb-0">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200">
                  <SlidersHorizontal className="h-4 w-4" />
                </div>
                <div>
                  <Dialog.Title className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    Phân công GVHD tự động
                  </Dialog.Title>
                  <Dialog.Description className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                    Phân bổ cân bằng theo GPA chính thức, hồ sơ CV và định hướng chuyên môn của giảng viên.
                  </Dialog.Description>
                </div>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Đóng hộp thoại phân công tự động"
                  className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                >
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>

            <div className="mt-4 -mb-px flex items-center gap-6" role="tablist" aria-label="Quy trình phân công tự động">
              {[
                { step: 1 as const, label: 'Cấu hình phân bổ', enabled: true },
                { step: 2 as const, label: 'Xem trước & Điều chỉnh', enabled: canEnterTab2 },
                { step: 3 as const, label: 'Xác nhận áp dụng', enabled: canEnterTab3 },
              ].map((item) => {
                const isActive = tab === item.step;
                return (
                  <button
                    key={item.step}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    disabled={!item.enabled}
                    onClick={() => item.enabled && setTab(item.step)}
                    className={`inline-flex items-center gap-2 border-b-2 py-2.5 text-xs font-medium transition-colors ${
                      !item.enabled
                        ? 'border-transparent text-slate-400 opacity-50 cursor-not-allowed'
                        : isActive
                          ? 'border-slate-900 text-slate-900 dark:border-indigo-400 dark:text-slate-100 cursor-pointer'
                          : 'border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200 cursor-pointer'
                    }`}
                  >
                    <span
                      className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-semibold tabular-nums ${
                        isActive
                          ? 'bg-slate-900 text-white dark:bg-indigo-500'
                          : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                      }`}
                    >
                      {item.step}
                    </span>
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Body */}
          <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5 text-xs">
            {/* TAB 1: Cấu hình phân bổ */}
            {tab === 1 && (
              <div className="space-y-5">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-4">
                    <FormField label="Đợt học phần áp dụng" required>
                      <select
                        value={autoOfferingId}
                        onChange={(e) => {
                          setAutoOfferingId(e.target.value);
                          setExcludedAdvisorIds([]);
                          clearPreview();
                        }}
                        className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs font-medium text-slate-800 dark:text-slate-100"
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
                        <span className="font-medium text-slate-800 dark:text-slate-100">
                          Giới hạn sinh viên / 1 GVHD
                        </span>
                        <Input
                          type="number"
                          min={1}
                          max={100}
                          value={maxPerAdvisor}
                          onChange={(e) => {
                            const val = Math.max(1, Math.min(100, Number(e.target.value) || 1));
                            setMaxPerAdvisor(val);
                            clearPreview();
                          }}
                          className="w-20 h-8 text-center font-semibold tabular-nums"
                        />
                      </div>
                      <input
                        type="range"
                        min={1}
                        max={20}
                        value={Math.min(20, maxPerAdvisor)}
                        onChange={(e) => {
                          setMaxPerAdvisor(Number(e.target.value));
                          clearPreview();
                        }}
                        className="w-full accent-slate-900 dark:accent-indigo-500 cursor-pointer"
                      />
                      <div className="flex justify-between text-[11px] text-slate-400 tabular-nums">
                        <span>1</span>
                        <span>5</span>
                        <span>10</span>
                        <span className="font-medium text-slate-600 dark:text-slate-300">
                          15 (mặc định)
                        </span>
                        <span>20</span>
                      </div>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        Mặc định tối đa {DEFAULT_MAX_SUPERVISIONS} SV/GV nếu Khoa chưa thiết lập hạn mức riêng.
                      </p>
                    </div>
                  </div>

                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
                    <p className="font-medium text-slate-800 dark:text-slate-100">
                      Nguyên tắc phân bổ tự động
                    </p>
                    <div className="space-y-2.5 text-slate-600 dark:text-slate-300 leading-relaxed">
                      <div className="rounded-lg border border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-3">
                        <p className="font-medium text-slate-900 dark:text-slate-100">
                          1. Chỉ phân công SV chưa có GVHD
                        </p>
                        <p className="mt-0.5 text-slate-500">
                          Giữ nguyên toàn bộ sinh viên đã phân công trước đó. Nếu cần đổi hoặc gỡ GVHD, Khoa thao tác trực tiếp trên bảng và nhập lý do.
                        </p>
                      </div>
                      <div className="rounded-lg border border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-3">
                        <p className="font-medium text-slate-900 dark:text-slate-100">
                          2. Cân bằng học lực &amp; khớp chuyên môn
                        </p>
                        <p className="mt-0.5 text-slate-500">
                          Chia đều sinh viên Xuất sắc, Giỏi, Khá theo GPA chính thức; ưu tiên khớp kỹ năng từ CV/hồ sơ với chuyên môn GVHD.
                        </p>
                      </div>
                      <div className="rounded-lg border border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-3">
                        <p className="font-medium text-slate-900 dark:text-slate-100">
                          3. Tôn trọng định mức hướng dẫn
                        </p>
                        <p className="mt-0.5 text-slate-500">
                          Áp dụng trần min(giới hạn đợt, định mức riêng GV; mặc định {DEFAULT_MAX_SUPERVISIONS} SV/GV) và bỏ qua GV đã loại trừ.
                        </p>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Compact Capacity Summary Bar */}
                <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-4 text-slate-600 dark:text-slate-300 tabular-nums">
                    <span>
                      Cần phân công:{' '}
                      <strong className="text-slate-900 dark:text-slate-100">
                        {liveCapacity.targetCount} SV
                      </strong>
                    </span>
                    <span>
                      GVHD tham gia:{' '}
                      <strong className="text-slate-900 dark:text-slate-100">
                        {liveCapacity.activeAdvisorsCount}
                      </strong>
                    </span>
                    <span>
                      Chỗ trống khả dụng:{' '}
                      <strong className="text-slate-900 dark:text-slate-100">
                        {liveCapacity.availableSlots}
                      </strong>
                    </span>
                  </div>
                  <span
                    className={`font-semibold tabular-nums ${
                      liveCapacity.enough
                        ? 'text-emerald-700 dark:text-emerald-400'
                        : 'text-amber-700 dark:text-amber-400'
                    }`}
                  >
                    {liveCapacity.enough ? 'Đủ chỉ tiêu' : `Thiếu ${liveCapacity.shortage} chỗ`}
                  </span>
                </div>

                {/* Advisor Participation Table */}
                <div className="rounded-lg border border-slate-200 dark:border-slate-800 overflow-hidden">
                  <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50/80 dark:bg-slate-800/50 px-4 py-2.5 border-b border-slate-200 dark:border-slate-800">
                    <span className="font-medium text-slate-800 dark:text-slate-100">
                      Danh sách GVHD tham gia đợt ({autoOfferingAdvisors.length - excludedAdvisorIds.length}/
                      {autoOfferingAdvisors.length})
                    </span>
                    <div className="flex items-center gap-3">
                      <button
                        type="button"
                        className="font-medium text-indigo-600 hover:underline dark:text-indigo-400 cursor-pointer"
                        onClick={() => {
                          setExcludedAdvisorIds([]);
                          clearPreview();
                        }}
                      >
                        Chọn tất cả
                      </button>
                      <button
                        type="button"
                        className="font-medium text-slate-500 hover:underline cursor-pointer"
                        onClick={() => {
                          setExcludedAdvisorIds(autoOfferingAdvisors.map((a) => a.user_id));
                          clearPreview();
                        }}
                      >
                        Bỏ chọn
                      </button>
                    </div>
                  </div>

                  {autoOfferingAdvisors.length === 0 ? (
                    <p className="p-4 text-amber-700 dark:text-amber-400">
                      Chưa có GVHD nào thuộc Khoa của đợt học phần này.
                    </p>
                  ) : (
                    <div className="max-h-64 overflow-y-auto">
                      <table className="w-full text-left border-collapse">
                        <thead className="sticky top-0 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 text-[11px] uppercase tracking-wider text-slate-500">
                          <tr>
                            <th className="w-10 px-4 py-2">Chọn</th>
                            <th className="px-3 py-2">Giảng viên</th>
                            <th className="px-3 py-2">Chuyên môn</th>
                            <th className="px-4 py-2 text-right">Tải đợt / Trần</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                          {autoOfferingAdvisors.map((adv) => {
                            const included = !excludedAdvisorIds.includes(adv.user_id);
                            const otherOfferings = Math.max(
                              0,
                              (adv.current_supervisions ?? 0) - (adv.offering_supervisions ?? 0),
                            );
                            const staffMax = adv.max_supervisions ?? DEFAULT_MAX_SUPERVISIONS;
                            const effCap = Math.min(
                              maxPerAdvisor,
                              Math.max(0, staffMax - otherOfferings),
                            );
                            return (
                              <tr
                                key={adv.user_id}
                                onClick={() => toggleExcludedAdvisor(adv.user_id)}
                                className={`cursor-pointer transition-colors ${
                                  included
                                    ? 'hover:bg-slate-50 dark:hover:bg-slate-800/40'
                                    : 'opacity-50 bg-slate-50/70 dark:bg-slate-900/40'
                                }`}
                              >
                                <td className="px-4 py-2.5">
                                  <input
                                    type="checkbox"
                                    checked={included}
                                    onChange={() => toggleExcludedAdvisor(adv.user_id)}
                                    onClick={(e) => e.stopPropagation()}
                                    aria-label={`Chọn ${adv.full_name}`}
                                    className="h-3.5 w-3.5 rounded border-slate-300 accent-slate-900 dark:accent-indigo-500"
                                  />
                                </td>
                                <td className="px-3 py-2.5 font-medium text-slate-900 dark:text-slate-100">
                                  {adv.title ? `${adv.title} ` : ''}
                                  {adv.full_name}
                                </td>
                                <td className="px-3 py-2.5 text-slate-500 dark:text-slate-400">
                                  {adv.expertise || 'Chưa cập nhật chuyên môn'}
                                </td>
                                <td className="px-4 py-2.5 text-right tabular-nums text-slate-700 dark:text-slate-300">
                                  {adv.offering_supervisions ?? 0} / {effCap} SV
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

            {/* TAB 2: Xem trước & Điều chỉnh */}
            {tab === 2 && previewData && (
              <div className="space-y-5">
                {previewData.unassigned.length > 0 && (
                  <div className="rounded-lg border border-amber-300 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 p-3.5 space-y-1.5 text-amber-900 dark:text-amber-200">
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-semibold flex items-center gap-1.5">
                        <AlertTriangle className="h-4 w-4 shrink-0" />
                        Còn {previewData.unassigned.length} sinh viên chưa đủ chỉ tiêu:
                      </p>
                      <Button size="sm" variant="outline" onClick={() => setTab(1)}>
                        Điều chỉnh cấu hình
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
                  <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50/80 dark:bg-rose-950/30 p-3 text-rose-700 dark:text-rose-300 font-medium">
                    Có giảng viên vượt quá trần hiệu lực sau khi bạn chỉnh tay. Vui lòng cân đối lại trước khi sang bước 3.
                  </div>
                )}

                {/* Balance Matrix Table */}
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Bảng cân bằng tải &amp; học lực theo GVHD
                  </h3>
                  <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                    <table className="w-full text-left border-collapse">
                      <thead className="bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-800 text-[11px] uppercase tracking-wider text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Giảng viên</th>
                          <th className="px-2.5 py-2 text-right">Hiện có</th>
                          <th className="px-2.5 py-2 text-right">Thêm</th>
                          <th className="px-2.5 py-2 text-right">Tổng / Trần</th>
                          <th className="px-2 py-2 text-center">XS</th>
                          <th className="px-2 py-2 text-center">Giỏi</th>
                          <th className="px-2 py-2 text-center">Khá</th>
                          <th className="px-2 py-2 text-center">Khác</th>
                          <th className="px-3 py-2 w-28">Tỷ lệ tải</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800 tabular-nums">
                        {livePreviewAdvisors.map((a) => {
                          const total = a.total_in_offering;
                          const otherCnt =
                            a.tier_counts.AVERAGE + a.tier_counts.WEAK + a.tier_counts.UNKNOWN;
                          const capDenom = Math.max(a.effective_cap, 1);
                          const pct = Math.min(100, Math.round((total / capDenom) * 100));
                          const over = !a.excluded && total > a.effective_cap;
                          return (
                            <tr
                              key={a.advisor_id}
                              className={a.excluded ? 'opacity-45 bg-slate-50/50 dark:bg-slate-900/40' : ''}
                            >
                              <td className="px-3 py-2 font-medium text-slate-900 dark:text-slate-100">
                                {a.title ? `${a.title} ` : ''}
                                {a.full_name}
                              </td>
                              <td className="px-2.5 py-2 text-right text-slate-500">
                                {a.existing_count}
                              </td>
                              <td className="px-2.5 py-2 text-right font-medium text-indigo-600 dark:text-indigo-400">
                                +{a.assigned_new_count}
                              </td>
                              <td
                                className={`px-2.5 py-2 text-right font-semibold ${
                                  over
                                    ? 'text-rose-600 dark:text-rose-400'
                                    : 'text-slate-900 dark:text-slate-100'
                                }`}
                              >
                                {total} / {a.effective_cap}
                              </td>
                              <td className="px-2 py-2 text-center text-slate-700 dark:text-slate-300">
                                {a.tier_counts.EXCELLENT}
                              </td>
                              <td className="px-2 py-2 text-center text-slate-700 dark:text-slate-300">
                                {a.tier_counts.GOOD}
                              </td>
                              <td className="px-2 py-2 text-center text-slate-700 dark:text-slate-300">
                                {a.tier_counts.FAIR}
                              </td>
                              <td className="px-2 py-2 text-center text-slate-500">{otherCnt}</td>
                              <td className="px-3 py-2">
                                <div className="h-1.5 w-20 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                                  <div
                                    className={`h-full transition-all ${
                                      over
                                        ? 'bg-rose-500'
                                        : pct >= 85
                                          ? 'bg-amber-500'
                                          : 'bg-slate-700 dark:bg-indigo-500'
                                    }`}
                                    style={{ width: `${pct}%` }}
                                  />
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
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
                        <thead className="bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-800 text-[11px] uppercase tracking-wider text-slate-500">
                          <tr>
                            <th className="px-3 py-2">Sinh viên</th>
                            <th className="px-3 py-2">GPA &amp; Học lực</th>
                            <th className="px-3 py-2">Hồ sơ CV</th>
                            <th className="px-3 py-2">GVHD đề xuất</th>
                            <th className="px-3 py-2">Tiêu chí phân bổ</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                          {previewData.proposals.map((p) => {
                            const selectedAdvId = previewOverrides[p.enrollment_id] ?? p.advisor_id;
                            return (
                              <tr key={p.enrollment_id}>
                                <td className="px-3 py-2.5 align-top">
                                  <p className="font-medium text-slate-900 dark:text-slate-100">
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
                                    className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                                      p.cv_status === 'READ'
                                        ? 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300'
                                        : p.cv_status === 'UNREADABLE'
                                          ? 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300'
                                          : 'border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-700 dark:bg-slate-800'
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
                                          className="rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-600 dark:text-slate-300"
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
                                    className="w-full rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-xs"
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

            {/* TAB 3: Xác nhận áp dụng */}
            {tab === 3 && previewData && (
              <div className="space-y-5">
                <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-4 space-y-1.5">
                  <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Xác nhận lưu kết quả phân công cho {previewData.proposals.length} sinh viên
                  </p>
                  <p className="text-slate-600 dark:text-slate-300 leading-relaxed">
                    Hệ thống sẽ cập nhật danh sách sinh viên đợt{' '}
                    <strong className="text-slate-900 dark:text-slate-100">
                      {previewData.offering_name}
                    </strong>
                    , đồng bộ các đề xuất đề tài chưa duyệt, ghi nhật ký Audit và gửi thông báo tới giảng viên cùng sinh viên.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-slate-200 dark:divide-slate-800 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                  <div className="p-4">
                    <p className="text-[11px] uppercase tracking-wider text-slate-500">
                      Sinh viên phân công
                    </p>
                    <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">
                      {previewData.proposals.length} SV
                    </p>
                  </div>
                  <div className="p-4">
                    <p className="text-[11px] uppercase tracking-wider text-slate-500">
                      Điều chỉnh bởi Khoa
                    </p>
                    <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">
                      {manualOverrideCount} SV
                    </p>
                  </div>
                  <div className="p-4">
                    <p className="text-[11px] uppercase tracking-wider text-slate-500">
                      GVHD nhận thông báo
                    </p>
                    <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">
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

          {/* Sticky Footer */}
          <div className="border-t border-slate-200 dark:border-slate-800 px-6 py-3.5 flex flex-wrap items-center justify-between gap-2 bg-white dark:bg-slate-900">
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
                  Tính toán phương án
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
                    Tính lại phương án
                  </Button>
                </div>
                <Button type="button" disabled={!canEnterTab3} onClick={() => setTab(3)}>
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
                  Xem lại bảng phân bổ
                </Button>
                <Button
                  type="button"
                  disabled={commitReason.trim().length < 3 || hasOverCapacityOverride}
                  loading={commitAutoMutation.isPending}
                  onClick={() => commitAutoMutation.mutate()}
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Xác nhận lưu phân công ({previewData?.proposals.length ?? 0} SV)
                </Button>
              </>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
