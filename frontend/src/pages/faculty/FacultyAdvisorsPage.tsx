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
  SlidersHorizontal,
  UserCheck,
  UserMinus,
  Users,
} from 'lucide-react';
import {
  thesesApi,
  type FacultyEnrollmentRow,
  type GpaTierCode,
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
  DEFAULT_MAX_SUPERVISIONS,
  buildAdvisorTierStats,
  computeAdvisorCapacitySummary,
  createEmptyTierCounts,
  filterAdvisorsByLoad,
  filterFacultyEnrollments,
  resolveAdvisorMaxCap,
  type AdvisorLoadFilter,
  type StudentStatusFilter,
  type TierFilter,
  type WorkspaceView,
} from './advisor-view-utils';

export function FacultyAdvisorsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [offeringFilter, setOfferingFilter] = useState<string>('ALL');
  const [activeView, setActiveView] = useState<WorkspaceView>('STUDENTS');
  const [statusFilter, setStatusFilter] = useState<StudentStatusFilter>('ALL');
  const [tierFilter, setTierFilter] = useState<TierFilter>('ALL');
  const [advisorFilter, setAdvisorFilter] = useState<string>('ALL');
  const [advisorLoadFilter, setAdvisorLoadFilter] = useState<AdvisorLoadFilter>('ALL');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkAdvisorId, setBulkAdvisorId] = useState<string>('');
  const [aiDrawerOpen, setAiDrawerOpen] = useState<boolean>(false);
  const [excelMenuOpen, setExcelMenuOpen] = useState<boolean>(false);
  const [recentlyAiIds, setRecentlyAiIds] = useState<string[]>([]);
  const [inlineSavingId, setInlineSavingId] = useState<string | null>(null);

  // Drawers
  const [selected, setSelected] = useState<FacultyEnrollmentRow | null>(null);
  const [nextAdvisorId, setNextAdvisorId] = useState<string>('');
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
  };

  const assignSingleMutation = useMutation({
    mutationFn: (payload: { advisor_id?: string | null; unassign_advisor?: boolean }) =>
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
    }: {
      enrollmentId: string;
      advisorId: string;
    }) => {
      setInlineSavingId(enrollmentId);
      return thesesApi.assignEnrollmentStaff(
        enrollmentId,
        advisorId ? { advisor_id: advisorId } : { unassign_advisor: true },
      );
    },
    onSuccess: (updated) => {
      toast({
        title: updated.assigned_advisor_id
          ? `Đã gán GVHD cho ${updated.student_name}`
          : `Đã gỡ GVHD của ${updated.student_name}`,
        variant: 'success',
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
    mutationFn: () => {
      if (selectedIds.length === 0) {
        throw new Error('Vui lòng chọn ít nhất 1 sinh viên.');
      }
      if (!bulkAdvisorId) {
        throw new Error('Vui lòng chọn GVHD để phân công hàng loạt.');
      }
      return thesesApi.bulkAssignEnrollmentStaff({
        enrollment_ids: selectedIds,
        advisor_id: bulkAdvisorId,
      });
    },
    onSuccess: (rows) => {
      toast({
        title: `Đã phân công GVHD cho ${rows.length} sinh viên`,
        variant: 'success',
      });
      setSelectedIds([]);
      setBulkAdvisorId('');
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

  const toggleAllVisible = () => {
    const visibleIds = filteredEnrollments.map((r) => r.enrollment_id);
    const allSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id));
    setSelectedIds(allSelected ? [] : visibleIds);
  };

  const columns: DataColumn<FacultyEnrollmentRow>[] = [
    {
      key: 'select',
      header: 'Chọn',
      render: (r) => (
        <input
          type="checkbox"
          aria-label={`Chọn ${r.student_name}`}
          checked={selectedIds.includes(r.enrollment_id)}
          onChange={() => toggleOne(r.enrollment_id)}
          className="h-4 w-4 rounded border-slate-300"
        />
      ),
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
      render: (r) => (
        <select
          aria-label={`Chọn nhanh GVHD cho ${r.student_name}`}
          disabled={inlineSavingId === r.enrollment_id}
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
            if (val === (r.assigned_advisor_id ?? '')) return;
            inlineAssignMutation.mutate({ enrollmentId: r.enrollment_id, advisorId: val });
          }}
          className="max-w-[210px] rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          {(!r.assigned_advisor_id || !r.assignment_id) && (
            <option value="">-- Chưa phân công --</option>
          )}
          {advisors.map((a) => (
            <option key={a.user_id} value={a.user_id}>
              {a.title ? `${a.title} ` : ''}
              {a.full_name} ({a.current_supervisions ?? 0}/{a.max_supervisions ?? DEFAULT_MAX_SUPERVISIONS})
            </option>
          ))}
        </select>
      ),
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
          }}
        >
          <UserCheck className="h-3.5 w-3.5" />
          Chi tiết
        </Button>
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
      exportValue: (a) => `${a.current_supervisions ?? 0}/${resolveAdvisorMaxCap(a.max_supervisions)}`,
      render: (a) => {
        const current = a.current_supervisions ?? 0;
        const maxCap = resolveAdvisorMaxCap(a.max_supervisions);
        const remaining = Math.max(0, maxCap - current);
        const ratio = maxCap > 0 ? current / maxCap : 0;
        const pct = Math.min(100, Math.round(ratio * 100));
        return (
          <div className="w-36 space-y-1.5 text-xs">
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
          </div>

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

              <Button type="button" size="sm" variant="outline" onClick={toggleAllVisible}>
                {filteredEnrollments.length > 0 &&
                filteredEnrollments.every((r) => selectedIds.includes(r.enrollment_id))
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
        ) : (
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
              onClick={() => bulkAssignMutation.mutate()}
            >
              <CheckSquare className="h-3.5 w-3.5" />
              Áp dụng ({selectedIds.length} SV)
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
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={!nextAdvisorId}
                  loading={assignSingleMutation.isPending}
                  onClick={() => assignSingleMutation.mutate({ advisor_id: nextAdvisorId })}
                >
                  Lưu GVHD
                </Button>
                {selected.assigned_advisor_id && !selected.assignment_id && (
                  <Button
                    size="sm"
                    variant="outline"
                    loading={assignSingleMutation.isPending}
                    onClick={() => assignSingleMutation.mutate({ unassign_advisor: true })}
                  >
                    <UserMinus className="h-3.5 w-3.5" />
                    Gỡ phân công GVHD
                  </Button>
                )}
              </div>
              {selected.assignment_id && (
                <p className="text-[11px] text-slate-500">
                  Sinh viên đã có đề tài ĐATN chính thức nên chỉ có thể chuyển sang GVHD khác.
                </p>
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
    </div>
  );
}
