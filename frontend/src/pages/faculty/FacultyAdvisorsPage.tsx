import React, { useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CheckSquare,
  ChevronDown,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  Filter,
  GraduationCap,
  History,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
  UserCheck,
  UserMinus,
  Users,
} from 'lucide-react';
import {
  thesesApi,
  type AdvisorHistoryAction,
  type AdvisorHistoryRow,
  type AdvisorHistorySource,
  type FacultyEnrollmentRow,
} from '../../features/theses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatGpa } from '../../lib/business-rules';
import { useToast } from '../../hooks/use-toast';
import type { StaffProfile } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { FilePreview } from '../../components/files/FilePreview';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { FormField, Select } from '../../components/ui/input';
import {
  AdvisorAutoAssignDrawer,
  TierPill,
  type OfferingOption,
} from './AdvisorAutoAssignDrawer';
import {
  AdvisorChangeReasonModal,
  type ChangeReasonMode,
} from './AdvisorChangeReasonModal';
import {
  DEFAULT_MAX_SUPERVISIONS,
  MIN_CHANGE_REASON_LENGTH,
  buildBulkReassignWarning,
  buildAdvisorTierStats,
  computeAdvisorCapacitySummary,
  countReassignedInBulk,
  createEmptyTierCounts,
  filterAdvisorsByLoad,
  filterFacultyEnrollments,
  formatHistoryActionLabel,
  formatHistorySourceLabel,
  getSelectableEnrollmentIds,
  isEnrollmentLockedForAdvisorChange,
  isProposalLockedForUnassign,
  isValidChangeReason,
  requiresChangeReasonForSingle,
  resolveAdvisorMaxCap,
  summarizeRollbackEligibility,
  type AdvisorLoadFilter,
  type StudentStatusFilter,
  type TierFilter,
  type WorkspaceView,
} from './advisor-view-utils';

interface PendingReasonRequest {
  mode: ChangeReasonMode;
  studentLabel: string;
  fromAdvisorLabel?: string;
  toAdvisorLabel?: string;
  warningNote?: string;
  affectedCount?: number;
  enrollmentId?: string;
  enrollmentIds?: string[];
  offeringId?: string;
  nextAdvisorId?: string;
}

const HISTORY_BADGE_STYLE: Record<AdvisorHistoryAction, string> = {
  ENROLLMENT_ADVISOR_ASSIGNED:
    'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300',
  ENROLLMENT_ADVISOR_REASSIGNED:
    'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300',
  ENROLLMENT_ADVISOR_UNASSIGNED:
    'border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300',
};

function formatDateTimeVi(iso: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function FacultyAdvisorsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [offeringFilter, setOfferingFilter] = useState<string>('ALL');
  const [activeView, setActiveView] = useState<WorkspaceView>('STUDENTS');
  const [statusFilter, setStatusFilter] = useState<StudentStatusFilter>('ALL');
  const [tierFilter, setTierFilter] = useState<TierFilter>('ALL');
  const [advisorFilter, setAdvisorFilter] = useState<string>('ALL');
  const [advisorLoadFilter, setAdvisorLoadFilter] = useState<AdvisorLoadFilter>('ALL');
  const [historyActionFilter, setHistoryActionFilter] = useState<'ALL' | AdvisorHistoryAction>('ALL');
  const [historySourceFilter, setHistorySourceFilter] = useState<'ALL' | AdvisorHistorySource>('ALL');
  const [historyAdvisorFilter, setHistoryAdvisorFilter] = useState<string>('ALL');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkAdvisorId, setBulkAdvisorId] = useState<string>('');
  const [aiDrawerOpen, setAiDrawerOpen] = useState<boolean>(false);
  const [excelMenuOpen, setExcelMenuOpen] = useState<boolean>(false);
  const [recentlyAiIds, setRecentlyAiIds] = useState<string[]>([]);
  const [inlineSavingId, setInlineSavingId] = useState<string | null>(null);
  const [pendingReason, setPendingReason] = useState<PendingReasonRequest | null>(null);

  // Drawers
  const [selected, setSelected] = useState<FacultyEnrollmentRow | null>(null);
  const [nextAdvisorId, setNextAdvisorId] = useState<string>('');
  const [drawerReason, setDrawerReason] = useState<string>('');
  const [advisorDetail, setAdvisorDetail] = useState<StaffProfile | null>(null);
  const [importErrors, setImportErrors] = useState<
    Array<{ row: number; student_code: string; message: string }>
  >([]);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const { data: enrollments = [] } = useQuery({
    queryKey: ['faculty-enrollments', offeringFilter],
    queryFn: () =>
      thesesApi.listFacultyEnrollments(offeringFilter === 'ALL' ? undefined : offeringFilter),
  });

  const { data: allEnrollments = [] } = useQuery({
    queryKey: ['faculty-enrollments', 'ALL'],
    queryFn: () => thesesApi.listFacultyEnrollments(undefined),
  });

  const { data: advisors = [] } = useQuery({
    queryKey: ['thesis-advisors', offeringFilter],
    queryFn: () => thesesApi.listAdvisors(offeringFilter === 'ALL' ? undefined : offeringFilter),
  });

  const {
    data: advisorHistory = [],
    isFetching: isFetchingHistory,
    refetch: refetchHistory,
  } = useQuery({
    queryKey: [
      'faculty-advisor-history',
      offeringFilter,
      historyActionFilter,
      historySourceFilter,
      historyAdvisorFilter,
    ],
    queryFn: () =>
      thesesApi.listAdvisorHistory({
        offering_id: offeringFilter === 'ALL' ? undefined : offeringFilter,
        action: historyActionFilter === 'ALL' ? undefined : historyActionFilter,
        source: historySourceFilter === 'ALL' ? undefined : historySourceFilter,
        advisor_id: historyAdvisorFilter === 'ALL' ? undefined : historyAdvisorFilter,
        limit: 200,
      }),
    enabled: activeView === 'HISTORY',
  });

  const { data: studentHistory = [] } = useQuery({
    queryKey: ['faculty-advisor-history', 'student', selected?.enrollment_id],
    queryFn: () =>
      thesesApi.listAdvisorHistory({
        enrollment_id: selected!.enrollment_id,
        limit: 50,
      }),
    enabled: Boolean(selected?.enrollment_id),
  });

  const offerings = useMemo<OfferingOption[]>(() => {
    const map = new Map<string, OfferingOption>();
    for (const e of allEnrollments) {
      if (!map.has(e.offering_id)) {
        map.set(e.offering_id, {
          id: e.offering_id,
          label: e.offering_name,
          faculty_id: e.faculty_id,
        });
      }
    }
    return Array.from(map.values());
  }, [allEnrollments]);

  const kpiStats = useMemo(() => {
    const total = enrollments.length;
    const assigned = enrollments.filter((e) => Boolean(e.assigned_advisor_id)).length;
    const unassigned = total - assigned;
    const pct = total > 0 ? Math.round((assigned / total) * 100) : 0;
    return { total, assigned, unassigned, pct };
  }, [enrollments]);

  const advisorTierStats = useMemo(() => buildAdvisorTierStats(enrollments), [enrollments]);

  const advisorSummary = useMemo(() => computeAdvisorCapacitySummary(advisors), [advisors]);

  const filteredEnrollments = useMemo(
    () =>
      filterFacultyEnrollments(enrollments, {
        statusFilter,
        tierFilter,
        advisorFilter,
      }),
    [enrollments, statusFilter, tierFilter, advisorFilter],
  );

  const filteredAdvisors = useMemo(
    () => filterAdvisorsByLoad(advisors, advisorLoadFilter),
    [advisors, advisorLoadFilter],
  );

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['faculty-enrollments'] });
    void queryClient.invalidateQueries({ queryKey: ['thesis-advisors'] });
    void queryClient.invalidateQueries({ queryKey: ['thesis-assignments'] });
    void queryClient.invalidateQueries({ queryKey: ['faculty-advisor-history'] });
  };

  const assignSingleMutation = useMutation({
    mutationFn: (payload: { advisor_id?: string | null; unassign_advisor?: boolean; reason?: string }) =>
      thesesApi.assignEnrollmentStaff(selected!.enrollment_id, payload),
    onSuccess: (updated) => {
      toast({
        title: updated.assigned_advisor_id
          ? 'Đã cập nhật Giảng viên hướng dẫn'
          : 'Đã gỡ phân công Giảng viên hướng dẫn',
        variant: 'success',
      });
      setSelected(updated);
      setNextAdvisorId(updated.assigned_advisor_id ?? '');
      setDrawerReason('');
      invalidateAll();
    },
    onError: (err) => {
      toast({
        title: 'Không thể cập nhật phân công',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const inlineAssignMutation = useMutation({
    mutationFn: ({
      enrollmentId,
      advisorId,
      reason,
    }: {
      enrollmentId: string;
      advisorId: string;
      reason?: string;
    }) => {
      setInlineSavingId(enrollmentId);
      return thesesApi.assignEnrollmentStaff(
        enrollmentId,
        advisorId ? { advisor_id: advisorId, reason } : { unassign_advisor: true, reason },
      );
    },
    onSuccess: (updated) => {
      toast({
        title: updated.assigned_advisor_id
          ? `Đã gán GVHD cho ${updated.student_name}`
          : `Đã gỡ GVHD của ${updated.student_name}`,
        variant: 'success',
      });
      setPendingReason(null);
      setSelected((prev) => {
        if (prev?.enrollment_id === updated.enrollment_id) {
          setNextAdvisorId(updated.assigned_advisor_id ?? '');
          setDrawerReason('');
          return updated;
        }
        return prev;
      });
      invalidateAll();
    },
    onError: (err) => {
      toast({
        title: 'Không thể phân công nhanh',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
    onSettled: () => {
      setInlineSavingId(null);
    },
  });

  const bulkAssignMutation = useMutation({
    mutationFn: (reason?: string) => {
      if (selectedIds.length === 0) {
        throw new Error('Vui lòng chọn ít nhất 1 sinh viên.');
      }
      if (!bulkAdvisorId) {
        throw new Error('Vui lòng chọn GVHD để phân công hàng loạt.');
      }
      return thesesApi.bulkAssignEnrollmentStaff({
        enrollment_ids: selectedIds,
        advisor_id: bulkAdvisorId,
        reason,
      });
    },
    onSuccess: (rows) => {
      toast({
        title: `Đã phân công GVHD cho ${rows.length} sinh viên`,
        variant: 'success',
      });
      setSelectedIds([]);
      setBulkAdvisorId('');
      setPendingReason(null);
      setSelected((prev) => {
        if (!prev) return prev;
        const matched = rows.find((r) => r.enrollment_id === prev.enrollment_id);
        if (matched) {
          setNextAdvisorId(matched.assigned_advisor_id ?? '');
          setDrawerReason('');
          return matched;
        }
        return prev;
      });
      invalidateAll();
    },
    onError: (err) => {
      toast({
        title: 'Lỗi phân công hàng loạt',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const rollbackMutation = useMutation({
    mutationFn: ({
      offeringId,
      reason,
      enrollmentIds,
    }: {
      offeringId: string;
      reason: string;
      enrollmentIds?: string[];
    }) =>
      thesesApi.rollbackOfferingAdvisors({
        offering_id: offeringId,
        reason,
        enrollment_ids: enrollmentIds,
      }),
    onSuccess: (res) => {
      toast({
        title: `Đã hoàn tác phân công GVHD cho ${res.reverted_count} sinh viên`,
        description:
          res.skipped_count > 0
            ? `Đã bỏ qua ${res.skipped_count} sinh viên đã có đề tài ĐATN hoặc đề xuất đang duyệt. Bạn có thể chia lại GVHD cho các sinh viên chưa phân công.`
            : 'Tất cả sinh viên đã trở về trạng thái Chưa có GVHD và sẵn sàng chia lại.',
        variant: 'success',
      });
      setSelectedIds([]);
      setRecentlyAiIds([]);
      setPendingReason(null);
      invalidateAll();
    },
    onError: (err) => {
      toast({
        title: 'Không thể hoàn tác phân công GVHD',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const exportTemplateMutation = useMutation({
    mutationFn: () =>
      thesesApi.exportEnrollmentTemplate(offeringFilter === 'ALL' ? undefined : offeringFilter),
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'phan-cong-gvhd-mau.xlsx';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast({ title: 'Đã tải file Excel mẫu phân công GVHD', variant: 'success' });
    },
    onError: (err) => {
      toast({
        title: 'Không thể tải file mẫu',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const importExcelMutation = useMutation({
    mutationFn: (file: File) =>
      thesesApi.importEnrollmentExcel(file, offeringFilter === 'ALL' ? undefined : offeringFilter),
    onSuccess: (res) => {
      setImportErrors([]);
      toast({
        title: `Import thành công ${res.updated_count} sinh viên`,
        description: 'Đã cập nhật GVHD và gửi thông báo tới giảng viên và sinh viên.',
        variant: 'success',
      });
      invalidateAll();
    },
    onError: (
      err: Error & {
        details?: { errors?: Array<{ row: number; student_code: string; message: string }> };
      },
    ) => {
      const rowErrors = err.details?.errors ?? [];
      setImportErrors(rowErrors);
      toast({
        title: 'Import Excel thất bại',
        description: extractApiErrorMessage(err),
        variant: 'error',
      });
    },
  });

  const toggleOne = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const selectableVisibleIds = useMemo(
    () => getSelectableEnrollmentIds(filteredEnrollments),
    [filteredEnrollments],
  );

  const toggleAllVisible = () => {
    const allSelected =
      selectableVisibleIds.length > 0 &&
      selectableVisibleIds.every((id) => selectedIds.includes(id));
    setSelectedIds(allSelected ? [] : selectableVisibleIds);
  };

  const columns: DataColumn<FacultyEnrollmentRow>[] = [
    {
      key: 'select',
      header: 'Chọn',
      render: (r) => {
        const locked = isEnrollmentLockedForAdvisorChange(r);
        return (
          <input
            type="checkbox"
            aria-label={`Chọn ${r.student_name}`}
            disabled={locked}
            title={locked ? 'Đã chốt ĐK bảo vệ — không thể đổi GVHD' : undefined}
            checked={!locked && selectedIds.includes(r.enrollment_id)}
            onChange={() => !locked && toggleOne(r.enrollment_id)}
            className="h-4 w-4 rounded border-slate-300 disabled:opacity-45 disabled:cursor-not-allowed"
          />
        );
      },
    },
    {
      key: 'student_name',
      header: 'Sinh viên',
      sortable: true,
      render: (r) => (
        <div className="space-y-0.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <p className="font-medium text-slate-900 dark:text-slate-100">{r.student_name}</p>
            {recentlyAiIds.includes(r.enrollment_id) && (
              <span className="rounded border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 dark:text-slate-300">
                Vừa phân công
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500">
            {r.student_code} {r.class_code ? `· ${r.class_code}` : ''} · {r.offering_name}
          </p>
        </div>
      ),
    },
    {
      key: 'gpa',
      header: 'GPA & Học lực',
      sortable: true,
      render: (r) => (
        <div className="flex flex-col items-start gap-1">
          <span className="text-xs font-semibold tabular-nums text-slate-900 dark:text-slate-100">
            {formatGpa(r.gpa)}
          </span>
          <TierPill tier={r.gpa_tier} label={r.gpa_tier_label} />
        </div>
      ),
    },
    {
      key: 'skills',
      header: 'CV & Kỹ năng',
      render: (r) => (
        <div className="max-w-[210px] space-y-1 text-xs">
          {r.latest_cv_file_id ? (
            <span className="inline-flex items-center gap-1 rounded bg-emerald-50 dark:bg-emerald-950/40 px-1.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
              <FileText className="h-3 w-3" />
              CV v{r.latest_cv_version ?? 1}
            </span>
          ) : (
            <span className="inline-flex items-center rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-500">
              Chưa nộp CV
            </span>
          )}
          {r.skills && (
            <p className="truncate text-slate-600 dark:text-slate-300" title={r.skills}>
              {r.skills}
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'advisor_name',
      header: 'GVHD (chọn nhanh)',
      sortable: true,
      render: (r) => {
        const defenseReadyLocked = r.defense_eligibility === 'READY';
        return (
          <div className="space-y-1">
            <select
              aria-label={`Chọn nhanh GVHD cho ${r.student_name}`}
              disabled={inlineSavingId === r.enrollment_id || defenseReadyLocked}
              title={
                defenseReadyLocked
                  ? 'Sinh viên đã chốt đủ điều kiện bảo vệ — không thể đổi GVHD'
                  : undefined
              }
              value={r.assigned_advisor_id ?? ''}
              onChange={(e) => {
                const val = e.target.value;
                if (!val && r.assignment_id) {
                  toast({
                    title: 'Không thể gỡ trực tiếp',
                    description: 'Sinh viên đã có đề tài ĐATN chính thức; vui lòng chuyển sang GVHD khác.',
                    variant: 'warning',
                  });
                  return;
                }
                if (!val && isProposalLockedForUnassign(r)) {
                  toast({
                    title: 'Không thể gỡ GVHD lúc này',
                    description:
                      'Sinh viên đang có đề xuất đề tài chờ duyệt; vui lòng chuyển sang GVHD khác thay vì gỡ phân công.',
                    variant: 'warning',
                  });
                  return;
                }
                if (val === (r.assigned_advisor_id ?? '')) return;
                if (r.assigned_advisor_id) {
                  const targetAdv = advisors.find((a) => a.user_id === val);
                  const warningNote = r.assignment_id
                    ? 'Sinh viên đã có đề tài ĐATN chính thức; hệ thống chỉ cho phép đổi khi chưa có đánh giá/lịch hội đồng.'
                    : r.proposal_status === 'ADVISOR_APPROVED'
                      ? 'Đề xuất đề tài đang ở trạng thái GVHD đã duyệt sẽ tự động chuyển về Chờ GVHD mới duyệt.'
                      : undefined;
                  setPendingReason({
                    mode: val ? 'REASSIGN_SINGLE' : 'UNASSIGN_SINGLE',
                    studentLabel: `Sinh viên: ${r.student_name} (${r.student_code}) · ${r.offering_name}`,
                    fromAdvisorLabel: `${r.advisor_title ? `${r.advisor_title} ` : ''}${r.advisor_name ?? 'GVHD hiện tại'}`,
                    toAdvisorLabel: targetAdv
                      ? `${targetAdv.title ? `${targetAdv.title} ` : ''}${targetAdv.full_name}`
                      : undefined,
                    warningNote,
                    enrollmentId: r.enrollment_id,
                    nextAdvisorId: val,
                  });
                  return;
                }
                inlineAssignMutation.mutate({ enrollmentId: r.enrollment_id, advisorId: val });
              }}
              className="max-w-[210px] rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {(!r.assigned_advisor_id ||
                (!r.assignment_id && !isProposalLockedForUnassign(r))) && (
                <option value="">-- Chưa phân công --</option>
              )}
              {advisors.map((a) => (
                <option key={a.user_id} value={a.user_id}>
                  {a.title ? `${a.title} ` : ''}
                  {a.full_name} ({a.current_supervisions ?? 0}/
                  {a.max_supervisions ?? DEFAULT_MAX_SUPERVISIONS})
                </option>
              ))}
            </select>
            {defenseReadyLocked && (
              <p className="text-[10px] font-medium text-amber-700 dark:text-amber-400">
                Đã chốt ĐK bảo vệ (khóa đổi GV)
              </p>
            )}
          </div>
        );
      },
    },
    {
      key: 'topic_title',
      header: 'Đề tài / Đề xuất',
      render: (r) => (
        <div className="max-w-[180px] space-y-1">
          <p className="truncate text-xs text-slate-700 dark:text-slate-300">
            {r.topic_title ?? r.proposed_title ?? 'Chưa đề xuất'}
          </p>
          {r.proposal_status && <StatusBadge status={r.proposal_status} />}
        </div>
      ),
    },
    {
      key: 'actions',
      header: 'Hồ sơ',
      align: 'right',
      render: (r) => (
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            setSelected(r);
            setNextAdvisorId(r.assigned_advisor_id ?? advisors[0]?.user_id ?? '');
            setDrawerReason('');
          }}
        >
          <UserCheck className="h-3.5 w-3.5" />
          Chi tiết
        </Button>
      ),
    },
  ];

  const historyColumns: DataColumn<AdvisorHistoryRow>[] = [
    {
      key: 'created_at',
      header: 'Thời gian',
      sortable: true,
      sortValue: (h) => h.created_at ?? '',
      render: (h) => (
        <span className="whitespace-nowrap text-xs tabular-nums text-slate-600 dark:text-slate-300">
          {formatDateTimeVi(h.created_at)}
        </span>
      ),
    },
    {
      key: 'action',
      header: 'Thao tác',
      sortable: true,
      render: (h) => (
        <div className="space-y-1">
          <span
            className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${HISTORY_BADGE_STYLE[h.action]}`}
          >
            {formatHistoryActionLabel(h.action)}
          </span>
          <p className="text-[11px] text-slate-500">{formatHistorySourceLabel(h.source)}</p>
        </div>
      ),
    },
    {
      key: 'student_name',
      header: 'Sinh viên',
      sortable: true,
      render: (h) => (
        <div className="space-y-0.5 text-xs">
          <p className="font-medium text-slate-900 dark:text-slate-100">{h.student_name}</p>
          <p className="text-slate-500">
            {h.student_code} · {h.offering_name}
          </p>
        </div>
      ),
    },
    {
      key: 'advisor_change',
      header: 'Thay đổi GVHD',
      render: (h) => (
        <div className="text-xs space-y-0.5">
          {h.from_advisor_name ? (
            <p className="text-slate-500">
              Từ: <span className="text-slate-700 dark:text-slate-300">{h.from_advisor_name}</span>
            </p>
          ) : null}
          <p className="font-medium text-slate-900 dark:text-slate-100">
            {h.to_advisor_name ? `Sang: ${h.to_advisor_name}` : 'Đã gỡ GVHD'}
          </p>
        </div>
      ),
    },
    {
      key: 'reason',
      header: 'Lý do',
      render: (h) => (
        <p className="max-w-[260px] text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          {h.reason || '—'}
        </p>
      ),
    },
    {
      key: 'actor_name',
      header: 'Người thực hiện',
      sortable: true,
      render: (h) => (
        <span className="text-xs text-slate-600 dark:text-slate-300">{h.actor_name || 'Hệ thống'}</span>
      ),
    },
  ];

  const advisorColumns: DataColumn<StaffProfile>[] = [
    {
      key: 'full_name',
      header: 'Giảng viên',
      sortable: true,
      sortValue: (a) => a.full_name ?? '',
      exportValue: (a) => `${a.title ? `${a.title} ` : ''}${a.full_name}`,
      render: (a) => (
        <div className="space-y-0.5">
          <p className="font-medium text-slate-900 dark:text-slate-100">
            {a.title ? `${a.title} ` : ''}
            {a.full_name}
          </p>
          <p className="text-xs text-slate-500">{a.staff_code}</p>
        </div>
      ),
    },
    {
      key: 'expertise',
      header: 'Chuyên môn',
      sortable: true,
      sortValue: (a) => a.expertise ?? '',
      render: (a) => (
        <p
          className="max-w-[260px] truncate text-xs text-slate-600 dark:text-slate-300"
          title={a.expertise || undefined}
        >
          {a.expertise || 'Chưa cập nhật chuyên môn'}
        </p>
      ),
    },
    {
      key: 'load',
      header: 'Định mức & Tải',
      sortable: true,
      sortValue: (a) => a.current_supervisions ?? 0,
      exportValue: (a) =>
        offeringFilter !== 'ALL'
          ? `${a.offering_supervisions ?? 0} đợt này (${a.current_supervisions ?? 0}/${resolveAdvisorMaxCap(a.max_supervisions)} tổng mở)`
          : `${a.current_supervisions ?? 0}/${resolveAdvisorMaxCap(a.max_supervisions)}`,
      render: (a) => {
        const current = a.current_supervisions ?? 0;
        const maxCap = resolveAdvisorMaxCap(a.max_supervisions);
        const remaining = Math.max(0, maxCap - current);
        const ratio = maxCap > 0 ? current / maxCap : 0;
        const pct = Math.min(100, Math.round(ratio * 100));
        return (
          <div className="w-44 space-y-1.5 text-xs">
            {offeringFilter !== 'ALL' ? (
              <div className="flex items-center justify-between gap-2 tabular-nums">
                <span className="font-semibold text-slate-900 dark:text-slate-100">
                  Đợt này: {a.offering_supervisions ?? 0} SV
                </span>
                <span
                  className={`text-[11px] font-medium ${
                    ratio >= 1
                      ? 'text-rose-600 dark:text-rose-400'
                      : ratio >= 0.85
                        ? 'text-amber-600 dark:text-amber-400'
                        : 'text-slate-500 dark:text-slate-400'
                  }`}
                >
                  Tổng mở: {current}/{maxCap}
                </span>
              </div>
            ) : (
              <div className="flex items-center justify-between gap-2 tabular-nums">
                <span
                  className={`font-semibold ${
                    ratio >= 1
                      ? 'text-rose-600 dark:text-rose-400'
                      : ratio >= 0.85
                        ? 'text-amber-600 dark:text-amber-400'
                        : 'text-slate-900 dark:text-slate-100'
                  }`}
                >
                  {current} / {maxCap} SV
                </span>
                <span className="text-[11px] text-slate-500">
                  {remaining > 0 ? `Còn ${remaining} chỗ` : 'Đủ định mức'}
                </span>
              </div>
            )}
            <div className="h-1.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
              <div
                className={`h-full transition-all ${
                  ratio >= 1
                    ? 'bg-rose-500'
                    : ratio >= 0.85
                      ? 'bg-amber-500'
                      : 'bg-slate-800 dark:bg-indigo-500'
                }`}
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        );
      },
    },
    {
      key: 'excellent',
      header: 'XS',
      align: 'center',
      sortable: true,
      sortValue: (a) => (advisorTierStats.get(a.user_id) ?? createEmptyTierCounts()).EXCELLENT,
      render: (a) => (
        <span className="tabular-nums text-xs font-medium text-emerald-700 dark:text-emerald-400">
          {(advisorTierStats.get(a.user_id) ?? createEmptyTierCounts()).EXCELLENT}
        </span>
      ),
    },
    {
      key: 'good',
      header: 'Giỏi',
      align: 'center',
      sortable: true,
      sortValue: (a) => (advisorTierStats.get(a.user_id) ?? createEmptyTierCounts()).GOOD,
      render: (a) => (
        <span className="tabular-nums text-xs font-medium text-indigo-700 dark:text-indigo-400">
          {(advisorTierStats.get(a.user_id) ?? createEmptyTierCounts()).GOOD}
        </span>
      ),
    },
    {
      key: 'fair',
      header: 'Khá',
      align: 'center',
      sortable: true,
      sortValue: (a) => (advisorTierStats.get(a.user_id) ?? createEmptyTierCounts()).FAIR,
      render: (a) => (
        <span className="tabular-nums text-xs font-medium text-sky-700 dark:text-sky-400">
          {(advisorTierStats.get(a.user_id) ?? createEmptyTierCounts()).FAIR}
        </span>
      ),
    },
    {
      key: 'other',
      header: 'Khác',
      align: 'center',
      sortable: true,
      sortValue: (a) => {
        const t = advisorTierStats.get(a.user_id) ?? createEmptyTierCounts();
        return t.AVERAGE + t.WEAK + t.UNKNOWN;
      },
      render: (a) => {
        const t = advisorTierStats.get(a.user_id) ?? createEmptyTierCounts();
        return (
          <span className="tabular-nums text-xs text-slate-500">
            {t.AVERAGE + t.WEAK + t.UNKNOWN}
          </span>
        );
      },
    },
    {
      key: 'actions',
      header: 'Thao tác',
      align: 'right',
      hideable: false,
      render: (a) => {
        const t = advisorTierStats.get(a.user_id) ?? createEmptyTierCounts();
        const inViewCount = t.EXCELLENT + t.GOOD + t.FAIR + t.AVERAGE + t.WEAK + t.UNKNOWN;
        return (
          <div className="inline-flex items-center justify-end gap-1.5">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                setAdvisorFilter(a.user_id);
                setStatusFilter('ALL');
                setActiveView('STUDENTS');
              }}
            >
              <Filter className="h-3.5 w-3.5" />
              Lọc bảng SV
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setAdvisorDetail(a)}
            >
              <Eye className="h-3.5 w-3.5" />
              Xem SV ({inViewCount})
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                setHistoryAdvisorFilter(a.user_id);
                setActiveView('HISTORY');
              }}
            >
              <History className="h-3.5 w-3.5" />
              Lịch sử
            </Button>
          </div>
        );
      },
    },
  ];

  return (
    <div className="space-y-5 pb-16">
      <PageHeader
        title="Phân công Giảng viên hướng dẫn"
        description="Quản lý phân công giảng viên hướng dẫn trực tiếp trên danh sách, qua tệp Excel hoặc chạy phân bổ tự động theo GPA và chuyên môn."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Chọn đợt học phần"
              value={offeringFilter}
              onChange={(e) => {
                setOfferingFilter(e.target.value);
                setSelectedIds([]);
                setAdvisorFilter('ALL');
                setHistoryAdvisorFilter('ALL');
              }}
              className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs font-medium text-slate-800 dark:text-slate-100"
            >
              <option value="ALL">Tất cả đợt đang mở</option>
              {offerings.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>

            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = '';
                if (file) {
                  importExcelMutation.mutate(file);
                }
              }}
            />

            <div className="relative">
              <Button
                type="button"
                variant="outline"
                loading={exportTemplateMutation.isPending || importExcelMutation.isPending}
                onClick={() => setExcelMenuOpen((v) => !v)}
              >
                <FileSpreadsheet className="h-4 w-4" />
                Excel
                <ChevronDown className="h-3.5 w-3.5" />
              </Button>
              {excelMenuOpen && (
                <div className="absolute right-0 mt-1.5 z-30 w-56 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-1.5 shadow-xl text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setExcelMenuOpen(false);
                      exportTemplateMutation.mutate();
                    }}
                    className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
                  >
                    <Download className="h-3.5 w-3.5 text-slate-500" />
                    Tải file Excel mẫu (.xlsx)
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setExcelMenuOpen(false);
                      fileInputRef.current?.click();
                    }}
                    className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5 text-indigo-500" />
                    Import phân công từ Excel
                  </button>
                </div>
              )}
            </div>
          </div>
        }
      />

      {importErrors.length > 0 && (
        <div className="rounded-xl border border-rose-200 dark:border-rose-900 bg-rose-50/70 dark:bg-rose-950/30 p-4 space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <p className="font-semibold text-rose-700 dark:text-rose-300">
              Chi tiết lỗi trong tệp Excel ({importErrors.length} dòng — chưa lưu thay đổi nào):
            </p>
            <Button type="button" size="sm" variant="outline" onClick={() => setImportErrors([])}>
              Đóng
            </Button>
          </div>
          <ul className="list-disc pl-5 space-y-1 text-rose-700 dark:text-rose-300 max-h-40 overflow-y-auto">
            {importErrors.map((er, idx) => (
              <li key={`${er.row}-${idx}`}>
                Dòng {er.row} {er.student_code ? `(${er.student_code})` : ''}: {er.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Unified 4-Column Metric Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 lg:divide-x divide-slate-200 dark:divide-slate-800 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
        <button
          type="button"
          onClick={() => {
            setActiveView('STUDENTS');
            setStatusFilter('ALL');
            setAdvisorFilter('ALL');
          }}
          className={`p-4 text-left transition-colors cursor-pointer border-b-2 ${
            activeView === 'STUDENTS' && statusFilter === 'ALL' && advisorFilter === 'ALL'
              ? 'border-b-slate-900 dark:border-b-indigo-400 bg-slate-50/70 dark:bg-slate-800/40'
              : 'border-b-transparent hover:bg-slate-50/60 dark:hover:bg-slate-800/30'
          }`}
        >
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Tổng sinh viên
          </p>
          <p className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">
            {kpiStats.total}
          </p>
        </button>

        <button
          type="button"
          onClick={() => {
            setActiveView('STUDENTS');
            setStatusFilter('UNASSIGNED_ADVISOR');
            setAdvisorFilter('ALL');
          }}
          className={`p-4 text-left transition-colors cursor-pointer border-b-2 ${
            activeView === 'STUDENTS' && statusFilter === 'UNASSIGNED_ADVISOR'
              ? 'border-b-amber-600 dark:border-b-amber-400 bg-slate-50/70 dark:bg-slate-800/40'
              : 'border-b-transparent hover:bg-slate-50/60 dark:hover:bg-slate-800/30'
          }`}
        >
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Chưa có GVHD
          </p>
          <p className="mt-1.5 text-2xl font-semibold tabular-nums text-amber-600 dark:text-amber-400">
            {kpiStats.unassigned}
          </p>
        </button>

        <button
          type="button"
          onClick={() => {
            setActiveView('STUDENTS');
            setStatusFilter('ASSIGNED');
            setAdvisorFilter('ALL');
          }}
          className={`p-4 text-left transition-colors cursor-pointer border-b-2 ${
            activeView === 'STUDENTS' && statusFilter === 'ASSIGNED'
              ? 'border-b-emerald-600 dark:border-b-emerald-400 bg-slate-50/70 dark:bg-slate-800/40'
              : 'border-b-transparent hover:bg-slate-50/60 dark:hover:bg-slate-800/30'
          }`}
        >
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Đã phân công
          </p>
          <p className="mt-1.5 text-2xl font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
            {kpiStats.assigned}
          </p>
        </button>

        <button
          type="button"
          onClick={() => setActiveView('ADVISORS')}
          className={`p-4 text-left transition-colors cursor-pointer border-b-2 ${
            activeView === 'ADVISORS'
              ? 'border-b-slate-900 dark:border-b-indigo-400 bg-slate-50/70 dark:bg-slate-800/40'
              : 'border-b-transparent hover:bg-slate-50/60 dark:hover:bg-slate-800/30'
          }`}
        >
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Tiến độ &amp; Tải GVHD
          </p>
          <div className="mt-2 flex items-center gap-2.5">
            <div className="flex-1 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
              <div
                className="h-full bg-slate-900 dark:bg-indigo-500 transition-all"
                style={{ width: `${kpiStats.pct}%` }}
              />
            </div>
            <span className="text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">
              {kpiStats.pct}%
            </span>
          </div>
          <p className="mt-1 text-[11px] text-slate-500 tabular-nums">
            {advisorSummary.advisorCount} GVHD · còn {advisorSummary.remainingSlots}/
            {advisorSummary.totalCapacity} chỗ
          </p>
        </button>
      </div>

      {/* Kiểu 1: Full-Width Dual-View Workspace (Sinh viên | Giảng viên) + Auto-Assign Trigger */}
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/60 px-4 py-3">
          <div
            role="tablist"
            aria-label="Chuyển khung danh sách"
            className="inline-flex items-center rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-100/80 dark:bg-slate-800/80 p-0.5"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeView === 'STUDENTS'}
              onClick={() => setActiveView('STUDENTS')}
              className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                activeView === 'STUDENTS'
                  ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
              }`}
            >
              <GraduationCap className="h-3.5 w-3.5" />
              <span>Sinh viên</span>
              <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-slate-700 dark:text-slate-300">
                {enrollments.length}
              </span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={activeView === 'ADVISORS'}
              onClick={() => setActiveView('ADVISORS')}
              className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                activeView === 'ADVISORS'
                  ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
              }`}
            >
              <Users className="h-3.5 w-3.5" />
              <span>Giảng viên</span>
              <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-slate-700 dark:text-slate-300">
                {advisors.length}
              </span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={activeView === 'HISTORY'}
              onClick={() => setActiveView('HISTORY')}
              className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                activeView === 'HISTORY'
                  ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
              }`}
            >
              <History className="h-3.5 w-3.5" />
              <span>Lịch sử</span>
              {(activeView === 'HISTORY' || advisorHistory.length > 0) && (
                <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-slate-700 dark:text-slate-300">
                  {advisorHistory.length}
                </span>
              )}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              loading={rollbackMutation.isPending}
              onClick={() => {
                const targetOfferingId =
                  offeringFilter !== 'ALL'
                    ? offeringFilter
                    : offerings.length === 1
                      ? offerings[0].id
                      : '';
                if (!targetOfferingId) {
                  toast({
                    title: 'Vui lòng chọn 1 đợt học phần cụ thể ở bộ lọc phía trên trước khi hoàn tác',
                    variant: 'error',
                  });
                  return;
                }
                const targetOffering = offerings.find((o) => o.id === targetOfferingId);
                const summary = summarizeRollbackEligibility(allEnrollments, targetOfferingId);
                if (summary.assignedCount === 0) {
                  toast({
                    title: 'Đợt học phần này chưa có sinh viên nào được phân công GVHD để hoàn tác',
                    variant: 'error',
                  });
                  return;
                }
                if (summary.eligibleCount === 0) {
                  toast({
                    title: 'Không thể hoàn tác vì tất cả sinh viên đã có đề tài hoặc đề xuất đang chờ duyệt',
                    variant: 'error',
                  });
                  return;
                }
                const warnParts: string[] = [];
                if (summary.lockedActiveThesisCount > 0) {
                  warnParts.push(`${summary.lockedActiveThesisCount} SV đã có đề tài ĐATN chính thức`);
                }
                if (summary.lockedProposalCount > 0) {
                  warnParts.push(`${summary.lockedProposalCount} SV có đề xuất đang chờ duyệt`);
                }
                setPendingReason({
                  mode: 'ROLLBACK_OFFERING',
                  studentLabel: `${targetOffering?.label ?? 'Đợt học phần'} · Sẽ hoàn tác ${summary.eligibleCount}/${summary.assignedCount} sinh viên về chưa có GVHD`,
                  fromAdvisorLabel: `${summary.eligibleCount} SV đã phân công GVHD`,
                  warningNote:
                    warnParts.length > 0
                      ? `Hệ thống sẽ tự động giữ nguyên ${warnParts.join(' và ')}.`
                      : undefined,
                  affectedCount: summary.eligibleCount,
                  offeringId: targetOfferingId,
                });
              }}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Hoàn tác cả đợt</span>
            </Button>

            <button
              type="button"
              onClick={() => setAiDrawerOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 dark:bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 dark:hover:bg-indigo-500 transition-colors cursor-pointer"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>Phân công tự động</span>
              {kpiStats.unassigned > 0 && (
                <span className="rounded bg-white/15 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums">
                  {kpiStats.unassigned} chờ
                </span>
              )}
            </button>
          </div>
        </div>

        {activeView === 'STUDENTS' ? (
          <div className="p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <div className="flex flex-wrap items-center gap-2.5">
                <Select
                  aria-label="Lọc trạng thái phân công"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value as StudentStatusFilter)}
                  className="w-auto min-w-[165px]"
                >
                  <option value="ALL">Tất cả trạng thái ({enrollments.length})</option>
                  <option value="UNASSIGNED_ADVISOR">Chưa có GVHD ({kpiStats.unassigned})</option>
                  <option value="ASSIGNED">Đã phân công ({kpiStats.assigned})</option>
                </Select>

                <Select
                  aria-label="Lọc theo học lực GPA"
                  value={tierFilter}
                  onChange={(e) => setTierFilter(e.target.value as TierFilter)}
                  className="w-auto min-w-[165px]"
                >
                  <option value="ALL">Mọi học lực GPA</option>
                  <option value="EXCELLENT">Xuất sắc (≥ 3.60)</option>
                  <option value="GOOD">Giỏi (3.20 – 3.59)</option>
                  <option value="FAIR">Khá (2.50 – 3.19)</option>
                  <option value="AVERAGE">Trung bình (2.00 – 2.49)</option>
                  <option value="WEAK">Yếu (&lt; 2.00)</option>
                  <option value="UNKNOWN">Chưa cập nhật GPA</option>
                </Select>

                <Select
                  aria-label="Lọc theo giảng viên hướng dẫn"
                  value={advisorFilter}
                  onChange={(e) => setAdvisorFilter(e.target.value)}
                  className="w-auto min-w-[190px]"
                >
                  <option value="ALL">Tất cả GVHD ({advisors.length})</option>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.title ? `${a.title} ` : ''}
                      {a.full_name} ({a.current_supervisions ?? 0}/
                      {resolveAdvisorMaxCap(a.max_supervisions)})
                    </option>
                  ))}
                </Select>

                {advisorFilter !== 'ALL' && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setAdvisorFilter('ALL')}
                  >
                    Xóa lọc GV
                  </Button>
                )}
              </div>

              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={selectableVisibleIds.length === 0}
                onClick={toggleAllVisible}
              >
                {selectableVisibleIds.length > 0 &&
                selectableVisibleIds.every((id) => selectedIds.includes(id))
                  ? 'Bỏ chọn tất cả'
                  : 'Chọn tất cả'}
              </Button>
            </div>

            <DataTable
              data={filteredEnrollments}
              columns={columns}
              rowKey={(r) => r.enrollment_id}
              pageSize={15}
              searchPlaceholder="Tìm sinh viên, mã SV, kỹ năng, GVHD, đề tài..."
            />
          </div>
        ) : activeView === 'ADVISORS' ? (
          <div className="p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <Select
                aria-label="Lọc theo tải hướng dẫn"
                value={advisorLoadFilter}
                onChange={(e) => setAdvisorLoadFilter(e.target.value as AdvisorLoadFilter)}
                className="w-auto min-w-[200px]"
              >
                <option value="ALL">Tất cả giảng viên ({advisors.length})</option>
                <option value="AVAILABLE">Còn chỗ trống</option>
                <option value="NEAR_FULL">Sắp đầy (≥ 85%)</option>
                <option value="FULL">Đã đủ định mức</option>
                <option value="EMPTY">Chưa phân sinh viên</option>
              </Select>

              <span className="text-xs text-slate-500">
                Mặc định tối đa {DEFAULT_MAX_SUPERVISIONS} SV / GVHD nếu Khoa chưa thiết lập hạn mức riêng.
              </span>
            </div>

            <DataTable
              data={filteredAdvisors}
              columns={advisorColumns}
              rowKey={(a) => a.user_id}
              pageSize={15}
              searchPlaceholder="Tìm tên giảng viên, mã cán bộ, chuyên môn..."
              emptyTitle="Không có giảng viên phù hợp"
            />
          </div>
        ) : (
          <div className="p-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <div className="flex flex-wrap items-center gap-2.5">
                <Select
                  aria-label="Lọc loại thao tác lịch sử"
                  value={historyActionFilter}
                  onChange={(e) =>
                    setHistoryActionFilter(e.target.value as 'ALL' | AdvisorHistoryAction)
                  }
                  className="w-auto min-w-[165px]"
                >
                  <option value="ALL">Tất cả thao tác</option>
                  <option value="ENROLLMENT_ADVISOR_ASSIGNED">Phân công mới</option>
                  <option value="ENROLLMENT_ADVISOR_REASSIGNED">Đổi GVHD</option>
                  <option value="ENROLLMENT_ADVISOR_UNASSIGNED">Gỡ GVHD</option>
                </Select>

                <Select
                  aria-label="Lọc nguồn thao tác lịch sử"
                  value={historySourceFilter}
                  onChange={(e) =>
                    setHistorySourceFilter(e.target.value as 'ALL' | AdvisorHistorySource)
                  }
                  className="w-auto min-w-[165px]"
                >
                  <option value="ALL">Tất cả nguồn</option>
                  <option value="MANUAL">Thủ công</option>
                  <option value="BULK">Hàng loạt</option>
                  <option value="EXCEL">Excel</option>
                  <option value="AUTO_ASSIGN">Tự động</option>
                  <option value="ASSIGNMENT_REASSIGN">Điều chỉnh ĐATN</option>
                  <option value="ROLLBACK">Hoàn tác đợt</option>
                </Select>

                <Select
                  aria-label="Lọc lịch sử theo giảng viên"
                  value={historyAdvisorFilter}
                  onChange={(e) => setHistoryAdvisorFilter(e.target.value)}
                  className="w-auto min-w-[190px]"
                >
                  <option value="ALL">Tất cả GVHD ({advisors.length})</option>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.title ? `${a.title} ` : ''}
                      {a.full_name} ({a.staff_code})
                    </option>
                  ))}
                </Select>

                {(historyActionFilter !== 'ALL' ||
                  historySourceFilter !== 'ALL' ||
                  historyAdvisorFilter !== 'ALL') && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setHistoryActionFilter('ALL');
                      setHistorySourceFilter('ALL');
                      setHistoryAdvisorFilter('ALL');
                    }}
                  >
                    Xóa bộ lọc
                  </Button>
                )}
              </div>

              <Button
                type="button"
                size="sm"
                variant="outline"
                loading={isFetchingHistory}
                onClick={() => void refetchHistory()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Làm mới
              </Button>
            </div>

            <DataTable
              data={advisorHistory}
              columns={historyColumns}
              rowKey={(h) => h.id}
              pageSize={15}
              searchPlaceholder="Tìm sinh viên, mã SV, GVHD cũ/mới, lý do, người thực hiện..."
              emptyTitle="Chưa có lịch sử phân công GVHD"
              emptyDescription="Các thao tác gán mới, đổi hoặc gỡ GVHD sẽ hiển thị chi tiết tại đây."
            />
          </div>
        )}
      </div>

      {/* Floating Bulk Action Bar (appears only when >= 1 student selected in Sinh viên view) */}
      {activeView === 'STUDENTS' && selectedIds.length > 0 && (
        <div className="sticky bottom-3 z-20 rounded-xl border border-indigo-400 dark:border-indigo-700 bg-white/95 dark:bg-slate-900/95 backdrop-blur px-4 py-3 shadow-xl flex flex-wrap items-center justify-between gap-3 text-xs">
          <span className="inline-flex items-center font-semibold text-slate-900 dark:text-slate-100">
            <Users className="h-4 w-4 mr-1.5 text-indigo-600 dark:text-indigo-400" />
            Đã chọn <strong className="mx-1 text-indigo-600 dark:text-indigo-400 tabular-nums">{selectedIds.length}</strong> sinh viên
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <Select
              aria-label="Chọn GVHD gán hàng loạt"
              value={bulkAdvisorId}
              onChange={(e) => setBulkAdvisorId(e.target.value)}
              className="w-auto min-w-[220px]"
            >
              <option value="">-- Chọn GVHD áp dụng --</option>
              {advisors.map((a) => (
                <option key={a.user_id} value={a.user_id}>
                  {a.title} {a.full_name} ({a.current_supervisions ?? 0}/{a.max_supervisions ?? DEFAULT_MAX_SUPERVISIONS})
                </option>
              ))}
            </Select>
            <Button
              size="sm"
              disabled={!bulkAdvisorId}
              loading={bulkAssignMutation.isPending}
              onClick={() => {
                const reassignCnt = countReassignedInBulk(enrollments, selectedIds, bulkAdvisorId);
                if (reassignCnt > 0) {
                  const targetAdv = advisors.find((a) => a.user_id === bulkAdvisorId);
                  setPendingReason({
                    mode: 'REASSIGN_BULK',
                    studentLabel: `${selectedIds.length} sinh viên được chọn (trong đó có ${reassignCnt} SV đổi từ GVHD khác)`,
                    fromAdvisorLabel: `${reassignCnt} SV có GVHD trước đó`,
                    toAdvisorLabel: targetAdv
                      ? `${targetAdv.title ? `${targetAdv.title} ` : ''}${targetAdv.full_name}`
                      : 'GVHD mới',
                    warningNote: buildBulkReassignWarning(enrollments, selectedIds, bulkAdvisorId),
                    affectedCount: reassignCnt,
                  });
                  return;
                }
                bulkAssignMutation.mutate(undefined);
              }}
            >
              <CheckSquare className="h-3.5 w-3.5" />
              Áp dụng ({selectedIds.length} SV)
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              loading={rollbackMutation.isPending}
              onClick={() => {
                const selectedRows = allEnrollments.filter((e) =>
                  selectedIds.includes(e.enrollment_id),
                );
                const offeringIds = Array.from(new Set(selectedRows.map((e) => e.offering_id)));
                if (offeringIds.length !== 1) {
                  toast({
                    title: 'Vui lòng chỉ chọn sinh viên trong cùng 1 đợt học phần để hoàn tác',
                    variant: 'error',
                  });
                  return;
                }
                const targetOfferingId = offeringIds[0];
                const summary = summarizeRollbackEligibility(
                  allEnrollments,
                  targetOfferingId,
                  selectedIds,
                );
                if (summary.assignedCount === 0) {
                  toast({
                    title: 'Các sinh viên đã chọn hiện chưa có GVHD để hoàn tác',
                    variant: 'error',
                  });
                  return;
                }
                if (summary.eligibleCount === 0) {
                  toast({
                    title:
                      'Tất cả sinh viên đã chọn đều đã có đề tài hoặc đề xuất đang chờ duyệt, không thể hoàn tác',
                    variant: 'error',
                  });
                  return;
                }
                const warnParts: string[] = [];
                if (summary.lockedActiveThesisCount > 0) {
                  warnParts.push(
                    `${summary.lockedActiveThesisCount} SV đã có đề tài ĐATN chính thức`,
                  );
                }
                if (summary.lockedProposalCount > 0) {
                  warnParts.push(`${summary.lockedProposalCount} SV có đề xuất đang chờ duyệt`);
                }
                setPendingReason({
                  mode: 'ROLLBACK_OFFERING',
                  studentLabel: `Hoàn tác ${summary.eligibleCount}/${selectedIds.length} sinh viên đã tích chọn về trạng thái Chưa có GVHD`,
                  fromAdvisorLabel: `${summary.eligibleCount} SV đã tích chọn`,
                  warningNote:
                    warnParts.length > 0
                      ? `Hệ thống sẽ tự động giữ nguyên ${warnParts.join(' và ')}.`
                      : undefined,
                  affectedCount: summary.eligibleCount,
                  offeringId: targetOfferingId,
                  enrollmentIds: selectedIds,
                });
              }}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Hoàn tác đã chọn
            </Button>
            <Button size="sm" variant="outline" onClick={() => setSelectedIds([])}>
              Bỏ chọn
            </Button>
          </div>
        </div>
      )}

      {/* Option 3 Slide-Over 3-Tab AI Studio */}
      <AdvisorAutoAssignDrawer
        open={aiDrawerOpen}
        onOpenChange={setAiDrawerOpen}
        offerings={offerings}
        activeOfferingFilter={offeringFilter}
        allEnrollments={allEnrollments}
        onCommitted={(assignedIds) => {
          setRecentlyAiIds(assignedIds);
          setActiveView('STUDENTS');
          invalidateAll();
        }}
      />

      {/* Single Enrollment Detail & CV Drawer */}
      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Hồ sơ & Phân công GVHD: ${selected?.student_name ?? ''}`}
        subtitle={selected ? `${selected.student_code} · ${selected.offering_name}` : undefined}
      >
        {selected && (
          <div className="space-y-6">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2 text-xs">
              <h3 className="text-sm font-semibold">Hồ sơ năng lực sinh viên</h3>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">GPA chính thức:</span>
                <div className="flex items-center gap-2">
                  <span className="font-semibold tabular-nums">{formatGpa(selected.gpa)}</span>
                  <TierPill tier={selected.gpa_tier} label={selected.gpa_tier_label} />
                </div>
              </div>
              {selected.program_name && (
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-500">Ngành:</span>
                  <span className="font-medium text-right">{selected.program_name}</span>
                </div>
              )}
              {selected.skills && (
                <div>
                  <p className="text-slate-500 mb-1">Kỹ năng / Định hướng:</p>
                  <p className="rounded bg-slate-50 dark:bg-slate-950/50 p-2 text-slate-700 dark:text-slate-200">
                    {selected.skills}
                  </p>
                </div>
              )}
              <div className="pt-1">
                <p className="text-slate-500 mb-1">CV mới nhất:</p>
                {selected.latest_cv_file_id ? (
                  <FilePreview
                    fileId={selected.latest_cv_file_id}
                    fileName={selected.latest_cv_file_name || 'CV_SinhVien.pdf'}
                  />
                ) : (
                  <p className="text-slate-400">Sinh viên chưa tải lên CV.</p>
                )}
              </div>
            </div>

            <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
              <h3 className="text-sm font-semibold">Phân công Giảng viên hướng dẫn (GVHD)</h3>
              <FormField label="Chọn GVHD">
                <Select
                  disabled={selected.defense_eligibility === 'READY'}
                  value={nextAdvisorId}
                  onChange={(e) => setNextAdvisorId(e.target.value)}
                >
                  <option value="">-- Chọn GVHD --</option>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.title} {a.full_name} ({a.current_supervisions ?? 0}/{a.max_supervisions ?? DEFAULT_MAX_SUPERVISIONS})
                    </option>
                  ))}
                </Select>
              </FormField>

              {selected.defense_eligibility === 'READY' && (
                <p className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 p-2.5 text-[11px] text-amber-800 dark:text-amber-300">
                  Sinh viên đã được chốt đủ điều kiện bảo vệ (READY) nên không thể thay đổi hoặc gỡ GVHD.
                </p>
              )}

              {selected.assigned_advisor_id &&
                nextAdvisorId &&
                nextAdvisorId !== selected.assigned_advisor_id &&
                selected.defense_eligibility !== 'READY' && (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <label
                      htmlFor="drawer-change-reason"
                      className="font-medium text-slate-700 dark:text-slate-200"
                    >
                      Lý do đổi GVHD{' '}
                      <span className="text-rose-500">(bắt buộc ≥ {MIN_CHANGE_REASON_LENGTH} ký tự)</span>
                    </label>
                    <span className="text-[11px] tabular-nums text-slate-400">
                      {drawerReason.trim().length}/{MIN_CHANGE_REASON_LENGTH}+
                    </span>
                  </div>
                  <textarea
                    id="drawer-change-reason"
                    rows={2}
                    value={drawerReason}
                    onChange={(e) => setDrawerReason(e.target.value)}
                    placeholder="Nhập rõ lý do khi chuyển sang GVHD mới..."
                    className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
                  />
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={
                    selected.defense_eligibility === 'READY' ||
                    !nextAdvisorId ||
                    nextAdvisorId === (selected.assigned_advisor_id ?? '') ||
                    (requiresChangeReasonForSingle(
                      selected.assigned_advisor_id,
                      nextAdvisorId,
                      false,
                    ) &&
                      !isValidChangeReason(drawerReason))
                  }
                  loading={assignSingleMutation.isPending}
                  onClick={() =>
                    assignSingleMutation.mutate({
                      advisor_id: nextAdvisorId,
                      reason: drawerReason.trim() || undefined,
                    })
                  }
                >
                  Lưu GVHD
                </Button>
                {selected.assigned_advisor_id &&
                  !selected.assignment_id &&
                  !isProposalLockedForUnassign(selected) &&
                  selected.defense_eligibility !== 'READY' && (
                  <Button
                    size="sm"
                    variant="outline"
                    loading={inlineAssignMutation.isPending}
                    onClick={() =>
                      setPendingReason({
                        mode: 'UNASSIGN_SINGLE',
                        studentLabel: `Sinh viên: ${selected.student_name} (${selected.student_code}) · ${selected.offering_name}`,
                        fromAdvisorLabel: `${selected.advisor_title ? `${selected.advisor_title} ` : ''}${selected.advisor_name ?? 'GVHD hiện tại'}`,
                        enrollmentId: selected.enrollment_id,
                        nextAdvisorId: '',
                      })
                    }
                  >
                    <UserMinus className="h-3.5 w-3.5" />
                    Gỡ phân công GVHD
                  </Button>
                )}
              </div>
              {selected.assignment_id && selected.defense_eligibility !== 'READY' && (
                <p className="text-[11px] text-slate-500">
                  Sinh viên đã có đề tài ĐATN chính thức nên không thể gỡ GVHD (chỉ chuyển sang GVHD khác khi chưa có đánh giá, bài nộp xác minh hoặc lịch hội đồng).
                </p>
              )}
              {!selected.assignment_id && isProposalLockedForUnassign(selected) && (
                <p className="text-[11px] text-slate-500">
                  Sinh viên đang có đề xuất đề tài chờ duyệt ({selected.proposal_status}); nếu cần điều chỉnh, vui lòng chuyển sang GVHD khác thay vì gỡ phân công.
                </p>
              )}
            </div>

            <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4 text-xs">
              <h3 className="text-sm font-semibold flex items-center gap-1.5">
                <History className="h-4 w-4 text-slate-500" />
                Lịch sử phân công của sinh viên ({studentHistory.length})
              </h3>
              {studentHistory.length === 0 ? (
                <p className="text-slate-500">Chưa có bản ghi thay đổi GVHD nào cho sinh viên này.</p>
              ) : (
                <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
                  {studentHistory.map((h) => (
                    <div
                      key={h.id}
                      className="rounded-lg border border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-2.5 space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span
                          className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${HISTORY_BADGE_STYLE[h.action]}`}
                        >
                          {formatHistoryActionLabel(h.action)} · {formatHistorySourceLabel(h.source)}
                        </span>
                        <span className="text-[11px] tabular-nums text-slate-500">
                          {formatDateTimeVi(h.created_at)}
                        </span>
                      </div>
                      <p className="font-medium text-slate-800 dark:text-slate-200">
                        {h.from_advisor_name ? `${h.from_advisor_name} → ` : ''}
                        {h.to_advisor_name ?? 'Đã gỡ GVHD'}
                      </p>
                      {h.reason && (
                        <p className="text-slate-600 dark:text-slate-300">Lý do: {h.reason}</p>
                      )}
                      <p className="text-[11px] text-slate-500">
                        Thực hiện: {h.actor_name || 'Hệ thống'}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </EntityDrawer>

      {/* Advisor Students Drawer */}
      <EntityDrawer
        open={Boolean(advisorDetail)}
        onOpenChange={(o) => !o && setAdvisorDetail(null)}
        title={`Sinh viên GV đang hướng dẫn: ${advisorDetail?.title ?? ''} ${advisorDetail?.full_name ?? ''}`}
        subtitle={
          advisorDetail
            ? `Hạn mức: ${advisorDetail.current_supervisions ?? 0} / ${advisorDetail.max_supervisions ?? DEFAULT_MAX_SUPERVISIONS} SV`
            : undefined
        }
      >
        {advisorDetail &&
          (() => {
            const supervised = enrollments.filter(
              (e) => e.assigned_advisor_id === advisorDetail.user_id,
            );
            if (supervised.length === 0) {
              return (
                <p className="text-sm text-slate-500">
                  Giảng viên này hiện chưa được phân công sinh viên nào trong đợt đang lọc.
                </p>
              );
            }
            return (
              <div className="space-y-3">
                {supervised.map((sv) => (
                  <div
                    key={sv.enrollment_id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm text-slate-900 dark:text-slate-100">
                        {sv.student_name} ({sv.student_code})
                      </span>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setAdvisorDetail(null);
                          setSelected(sv);
                          setNextAdvisorId(sv.assigned_advisor_id ?? advisors[0]?.user_id ?? '');
                          setDrawerReason('');
                        }}
                      >
                        Điều chỉnh
                      </Button>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-slate-500">
                      <span>
                        {sv.class_code ? `Lớp ${sv.class_code} · ` : ''}
                        {sv.offering_name}
                      </span>
                      <span className="font-semibold tabular-nums text-slate-700 dark:text-slate-300">
                        GPA: {formatGpa(sv.gpa)}
                      </span>
                      <TierPill tier={sv.gpa_tier} label={sv.gpa_tier_label} />
                    </div>
                    <p className="text-slate-700 dark:text-slate-300">
                      Đề tài: {sv.topic_title ?? sv.proposed_title ?? 'Chưa đề xuất đề tài'}
                    </p>
                  </div>
                ))}
              </div>
            );
          })()}
      </EntityDrawer>

      <AdvisorChangeReasonModal
        open={Boolean(pendingReason)}
        mode={pendingReason?.mode ?? 'REASSIGN_SINGLE'}
        studentLabel={pendingReason?.studentLabel ?? ''}
        fromAdvisorLabel={pendingReason?.fromAdvisorLabel}
        toAdvisorLabel={pendingReason?.toAdvisorLabel}
        warningNote={pendingReason?.warningNote}
        affectedCount={pendingReason?.affectedCount}
        loading={
          inlineAssignMutation.isPending ||
          bulkAssignMutation.isPending ||
          rollbackMutation.isPending
        }
        onCancel={() => setPendingReason(null)}
        onConfirm={(reason) => {
          if (!pendingReason) return;
          if (pendingReason.mode === 'ROLLBACK_OFFERING' && pendingReason.offeringId) {
            rollbackMutation.mutate({
              offeringId: pendingReason.offeringId,
              reason,
              enrollmentIds: pendingReason.enrollmentIds,
            });
          } else if (pendingReason.mode === 'REASSIGN_BULK') {
            bulkAssignMutation.mutate(reason);
          } else if (pendingReason.enrollmentId) {
            inlineAssignMutation.mutate({
              enrollmentId: pendingReason.enrollmentId,
              advisorId: pendingReason.nextAdvisorId ?? '',
              reason,
            });
          }
        }}
      />
    </div>
  );
}
