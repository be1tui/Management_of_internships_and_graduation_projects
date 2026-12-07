import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import {
  AlertTriangle,
  CheckCircle2,
  CheckSquare,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  Sparkles,
  UserCheck,
  UserMinus,
  Users,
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
import type { StaffProfile } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { FilePreview } from '../../components/files/FilePreview';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';

type FilterMode = 'ALL' | 'UNASSIGNED_ADVISOR' | 'ASSIGNED';
type TierFilter = 'ALL' | GpaTierCode;

const TIER_BADGE_STYLE: Record<GpaTierCode, string> = {
  EXCELLENT: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300',
  GOOD: 'bg-indigo-100 text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300',
  FAIR: 'bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300',
  AVERAGE: 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300',
  WEAK: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
  UNKNOWN: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
};

const TIER_LABEL: Record<GpaTierCode, string> = {
  EXCELLENT: 'Xuất sắc',
  GOOD: 'Giỏi',
  FAIR: 'Khá',
  AVERAGE: 'Trung bình',
  WEAK: 'Yếu',
  UNKNOWN: 'Chưa cập nhật',
};

function TierPill({ tier, label }: { tier?: GpaTierCode; label?: string }) {
  const code = tier ?? 'UNKNOWN';
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${TIER_BADGE_STYLE[code]}`}
    >
      {label ?? TIER_LABEL[code]}
    </span>
  );
}

export function FacultyAdvisorsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [offeringFilter, setOfferingFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<FilterMode>('ALL');
  const [tierFilter, setTierFilter] = useState<TierFilter>('ALL');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkAdvisorId, setBulkAdvisorId] = useState<string>('');

  // Auto-assign controls
  const [autoOfferingId, setAutoOfferingId] = useState<string>('');
  const [maxPerAdvisor, setMaxPerAdvisor] = useState<string>('10');
  const [autoMode, setAutoMode] = useState<AutoAssignMode>('UNASSIGNED_ONLY');
  const [excludedAdvisorIds, setExcludedAdvisorIds] = useState<string[]>([]);
  const [previewData, setPreviewData] = useState<AutoAssignPreviewResponse | null>(null);
  const [previewOverrides, setPreviewOverrides] = useState<Record<string, string>>({});

  // Single drawer & advisor detail drawer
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

  const offerings = useMemo(() => {
    const map = new Map<string, { id: string; label: string; faculty_id: string }>();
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

  useEffect(() => {
    if (!autoOfferingId && offerings.length > 0) {
      setAutoOfferingId(offerings[0].id);
    }
  }, [autoOfferingId, offerings]);

  const { data: autoOfferingAdvisors = [] } = useQuery({
    queryKey: ['thesis-advisors', 'auto', autoOfferingId],
    queryFn: () => thesesApi.listAdvisors(autoOfferingId),
    enabled: Boolean(autoOfferingId),
  });

  const advisorTierStats = useMemo(() => {
    const map = new Map<string, Record<GpaTierCode, number>>();
    for (const e of enrollments) {
      if (!e.assigned_advisor_id) continue;
      const current = map.get(e.assigned_advisor_id) ?? {
        EXCELLENT: 0,
        GOOD: 0,
        FAIR: 0,
        AVERAGE: 0,
        WEAK: 0,
        UNKNOWN: 0,
      };
      const tier = e.gpa_tier ?? 'UNKNOWN';
      current[tier] += 1;
      map.set(e.assigned_advisor_id, current);
    }
    return map;
  }, [enrollments]);

  const filteredEnrollments = useMemo(() => {
    return enrollments.filter((e) => {
      if (statusFilter === 'UNASSIGNED_ADVISOR' && e.assigned_advisor_id) return false;
      if (statusFilter === 'ASSIGNED' && !e.assigned_advisor_id) return false;
      if (tierFilter !== 'ALL' && (e.gpa_tier ?? 'UNKNOWN') !== tierFilter) return false;
      return true;
    });
  }, [enrollments, statusFilter, tierFilter]);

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

  const previewAutoMutation = useMutation({
    mutationFn: () => {
      const parsedCap = Number(maxPerAdvisor);
      if (!autoOfferingId) {
        throw new Error('Vui lòng chọn đợt học phần.');
      }
      if (!Number.isInteger(parsedCap) || parsedCap < 1 || parsedCap > 100) {
        throw new Error('Số SV tối đa / 1 GVHD phải là số nguyên từ 1 đến 100.');
      }
      return thesesApi.previewAutoAssign({
        offering_id: autoOfferingId,
        max_students_per_advisor: parsedCap,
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
    },
    onError: (err) => {
      toast({
        title: 'Không thể chạy phân công tự động',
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
      });
    },
    onSuccess: (res) => {
      toast({
        title: `Đã lưu phân công GVHD cho ${res.updated_count} sinh viên`,
        description: 'Hệ thống đã cập nhật phân công, ghi nhật ký và gửi thông báo.',
        variant: 'success',
      });
      setPreviewData(null);
      setPreviewOverrides({});
      invalidateAll();
    },
    onError: (err) => {
      toast({
        title: 'Không thể lưu phân công tự động',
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

  // Live recomputed advisor distribution inside preview modal (reflecting manual overrides)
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
    // Subtract initially proposed counts so we recompute from fixed baseline + current overrides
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

  const toggleOne = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleAllVisible = () => {
    const visibleIds = filteredEnrollments.map((r) => r.enrollment_id);
    const allSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id));
    setSelectedIds(allSelected ? [] : visibleIds);
  };

  const toggleExcludedAdvisor = (advisorId: string) => {
    setExcludedAdvisorIds((prev) =>
      prev.includes(advisorId) ? prev.filter((id) => id !== advisorId) : [...prev, advisorId],
    );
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
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.student_name}</p>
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
      header: 'Hồ sơ & CV',
      render: (r) => (
        <div className="max-w-[220px] space-y-1 text-xs">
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
      header: 'GVHD được phân công',
      sortable: true,
      render: (r) =>
        r.advisor_name ? (
          <span className="text-xs font-medium text-slate-900 dark:text-slate-100">
            {r.advisor_title ? `${r.advisor_title} ` : ''}
            {r.advisor_name}
          </span>
        ) : (
          <span className="text-xs text-amber-600 dark:text-amber-400 font-medium">
            Chưa phân công GVHD
          </span>
        ),
    },
    {
      key: 'topic_title',
      header: 'Đề tài / Đề xuất',
      render: (r) => (
        <div className="max-w-xs space-y-1">
          <p className="truncate text-xs text-slate-700 dark:text-slate-300">
            {r.topic_title ?? r.proposed_title ?? 'Chưa đề xuất đề tài'}
          </p>
          {r.proposal_status && <StatusBadge status={r.proposal_status} />}
        </div>
      ),
    },
    {
      key: 'actions',
      header: 'Thao tác',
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
          Phân công
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Phân công Giảng viên hướng dẫn"
        description="Khoa phân công GVHD thủ công, qua Excel hoặc chạy phân công tự động cân bằng theo tầng học lực (GPA), CV và hồ sơ sinh viên."
        actions={
          <div className="flex flex-wrap gap-2">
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
            <Button
              type="button"
              variant="outline"
              loading={exportTemplateMutation.isPending}
              onClick={() => exportTemplateMutation.mutate()}
            >
              <Download className="h-4 w-4" />
              Tải Excel mẫu
            </Button>
            <Button
              type="button"
              variant="outline"
              loading={importExcelMutation.isPending}
              onClick={() => fileInputRef.current?.click()}
            >
              <FileSpreadsheet className="h-4 w-4" />
              Import Excel phân công
            </Button>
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

      {/* Auto-Assign Card */}
      <Card className="border-indigo-200/80 dark:border-indigo-900/60">
        <CardHeader>
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <div>
              <h2 className="text-sm font-semibold">
                Phân công GVHD tự động theo GPA, CV và Hồ sơ sinh viên
              </h2>
              <p className="text-xs text-slate-500">
                Hệ thống đọc GPA chính thức, kỹ năng hồ sơ và nội dung CV (PDF/DOCX) để chia đều SV Xuất sắc, Giỏi, Khá, Trung bình cho từng GVHD và ưu tiên khớp chuyên môn.
              </p>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <FormField label="Đợt học phần" required>
              <Select
                value={autoOfferingId}
                onChange={(e) => {
                  setAutoOfferingId(e.target.value);
                  setExcludedAdvisorIds([]);
                }}
              >
                <option value="">-- Chọn đợt học phần --</option>
                {offerings.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.label}
                  </option>
                ))}
              </Select>
            </FormField>

            <FormField label="Tối đa SV / 1 GVHD" required>
              <Input
                type="number"
                min={1}
                max={100}
                value={maxPerAdvisor}
                onChange={(e) => setMaxPerAdvisor(e.target.value)}
              />
            </FormField>

            <FormField label="Phạm vi áp dụng">
              <Select
                value={autoMode}
                onChange={(e) => setAutoMode(e.target.value as AutoAssignMode)}
              >
                <option value="UNASSIGNED_ONLY">Chỉ phân công SV chưa có GVHD</option>
                <option value="REBALANCE_WITHOUT_ASSIGNMENT">
                  Chia lại toàn bộ SV chưa duyệt đề tài
                </option>
              </Select>
            </FormField>

            <div className="flex items-end">
              <Button
                type="button"
                className="w-full"
                disabled={!autoOfferingId}
                loading={previewAutoMutation.isPending}
                onClick={() => previewAutoMutation.mutate()}
              >
                <Sparkles className="h-4 w-4" />
                Chạy tự động (Xem trước)
              </Button>
            </div>
          </div>

          {autoOfferingId && (
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40 p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium text-slate-700 dark:text-slate-200">
                  Giảng viên hướng dẫn tham gia đợt ({autoOfferingAdvisors.length - excludedAdvisorIds.length}/
                  {autoOfferingAdvisors.length} GV):
                </span>
                <div className="flex gap-2">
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
                <p className="text-xs text-amber-600">
                  Chưa có GVHD nào thuộc Khoa của đợt học phần này.
                </p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {autoOfferingAdvisors.map((adv) => {
                    const included = !excludedAdvisorIds.includes(adv.user_id);
                    return (
                      <label
                        key={adv.user_id}
                        className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs cursor-pointer transition-colors ${
                          included
                            ? 'border-indigo-300 bg-white text-slate-800 dark:border-indigo-800 dark:bg-slate-900 dark:text-slate-100'
                            : 'border-slate-200 bg-slate-100 text-slate-400 line-through dark:border-slate-800 dark:bg-slate-900/40'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={included}
                          onChange={() => toggleExcludedAdvisor(adv.user_id)}
                          className="h-3.5 w-3.5 rounded"
                        />
                        <span className="font-medium">
                          {adv.title ? `${adv.title} ` : ''}
                          {adv.full_name}
                        </span>
                        <span className="text-[11px] text-slate-400 tabular-nums">
                          ({adv.offering_supervisions ?? 0}/{adv.max_supervisions ?? maxPerAdvisor})
                        </span>
                      </label>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Advisor Load & Tier Distribution Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {advisors.map((a) => {
          const tiers = advisorTierStats.get(a.user_id);
          return (
            <div
              key={a.user_id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs space-y-2"
            >
              <div className="space-y-1">
                <p className="font-semibold text-sm text-slate-900 dark:text-slate-100">
                  {a.title} {a.full_name}
                </p>
                <p className="text-slate-500">{a.expertise || 'Chưa cập nhật chuyên môn'}</p>
              </div>
              {tiers && (
                <div className="flex flex-wrap gap-1.5 text-[11px] tabular-nums">
                  <span className="rounded bg-emerald-50 dark:bg-emerald-950/50 px-1.5 py-0.5 text-emerald-700 dark:text-emerald-300">
                    XS: {tiers.EXCELLENT}
                  </span>
                  <span className="rounded bg-indigo-50 dark:bg-indigo-950/50 px-1.5 py-0.5 text-indigo-700 dark:text-indigo-300">
                    Giỏi: {tiers.GOOD}
                  </span>
                  <span className="rounded bg-sky-50 dark:bg-sky-950/50 px-1.5 py-0.5 text-sky-700 dark:text-sky-300">
                    Khá: {tiers.FAIR}
                  </span>
                  <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-slate-600 dark:text-slate-300">
                    Khác: {tiers.AVERAGE + tiers.WEAK + tiers.UNKNOWN}
                  </span>
                </div>
              )}
              <div className="flex items-center justify-between gap-2 pt-1">
                <p className="font-medium text-indigo-600 dark:text-indigo-400 tabular-nums">
                  Đang hướng dẫn: {a.current_supervisions ?? 0} / {a.max_supervisions ?? 'Không giới hạn'} SV
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setAdvisorDetail(a)}
                >
                  <Eye className="h-3.5 w-3.5" />
                  Xem SV
                </Button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Filters & Bulk Assign Bar */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <FormField label="Lọc theo đợt ĐATN">
            <Select value={offeringFilter} onChange={(e) => setOfferingFilter(e.target.value)}>
              <option value="ALL">Tất cả đợt đang mở</option>
              {offerings.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </Select>
          </FormField>

          <FormField label="Trạng thái phân công">
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as FilterMode)}
            >
              <option value="ALL">Tất cả sinh viên ({enrollments.length})</option>
              <option value="UNASSIGNED_ADVISOR">Chưa có GVHD</option>
              <option value="ASSIGNED">Đã phân công GVHD</option>
            </Select>
          </FormField>

          <FormField label="Lọc theo học lực (GPA)">
            <Select
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value as TierFilter)}
            >
              <option value="ALL">Tất cả trình độ</option>
              <option value="EXCELLENT">Xuất sắc (≥ 3.60)</option>
              <option value="GOOD">Giỏi (3.20 – 3.59)</option>
              <option value="FAIR">Khá (2.50 – 3.19)</option>
              <option value="AVERAGE">Trung bình (2.00 – 2.49)</option>
              <option value="WEAK">Yếu (&lt; 2.00)</option>
              <option value="UNKNOWN">Chưa cập nhật GPA</option>
            </Select>
          </FormField>

          <div className="flex items-end justify-between gap-2 text-xs text-slate-500 pb-2">
            <span className="inline-flex items-center">
              <Users className="h-4 w-4 mr-1.5 text-indigo-500" />
              Đã chọn <strong className="mx-1 text-slate-900 dark:text-slate-100">{selectedIds.length}</strong> SV
            </span>
            <Button type="button" size="sm" variant="outline" onClick={toggleAllVisible}>
              {filteredEnrollments.length > 0 &&
              filteredEnrollments.every((r) => selectedIds.includes(r.enrollment_id))
                ? 'Bỏ chọn tất cả'
                : 'Chọn tất cả'}
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2 border-t border-slate-100 dark:border-slate-800">
          <FormField label="Phân công hàng loạt GVHD">
            <Select value={bulkAdvisorId} onChange={(e) => setBulkAdvisorId(e.target.value)}>
              <option value="">-- Chọn Giảng viên hướng dẫn --</option>
              {advisors.map((a) => (
                <option key={a.user_id} value={a.user_id}>
                  {a.title} {a.full_name} ({a.current_supervisions ?? 0}/{a.max_supervisions ?? '∞'})
                </option>
              ))}
            </Select>
          </FormField>

          <div className="flex items-end">
            <Button
              disabled={selectedIds.length === 0 || !bulkAdvisorId}
              loading={bulkAssignMutation.isPending}
              onClick={() => bulkAssignMutation.mutate()}
              className="w-full"
            >
              <CheckSquare className="h-4 w-4" />
              Áp dụng cho {selectedIds.length} SV
            </Button>
          </div>
        </div>
      </div>

      <DataTable
        data={filteredEnrollments}
        columns={columns}
        rowKey={(r) => r.enrollment_id}
        searchPlaceholder="Tìm sinh viên, mã SV, kỹ năng, GVHD, đề tài..."
      />

      {/* Preview Auto-Assign Modal */}
      <Dialog.Root
        open={Boolean(previewData)}
        onOpenChange={(open) => {
          if (!open && !commitAutoMutation.isPending) setPreviewData(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-[2px]" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex max-h-[90vh] w-[95vw] max-w-6xl -translate-x-1/2 -translate-y-1/2 flex-col rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl focus:outline-none">
            <div className="flex items-start justify-between gap-3 border-b border-slate-200 dark:border-slate-800 px-6 py-4">
              <div>
                <Dialog.Title className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Xem trước phân công GVHD tự động — {previewData?.offering_name}
                </Dialog.Title>
                <Dialog.Description className="text-xs text-slate-500">
                  Trần đợt: {previewData?.max_students_per_advisor} SV/GVHD · Bạn có thể điều chỉnh lại GVHD cho từng sinh viên trước khi xác nhận lưu.
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Đóng xem trước"
                  className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>

            {previewData && (
              <div className="flex-1 overflow-y-auto p-6 space-y-6 text-xs">
                {/* Summary KPIs */}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3">
                    <p className="text-slate-500">Tổng SV trong đợt</p>
                    <p className="mt-1 text-lg font-bold tabular-nums">
                      {previewData.summary.total_active_enrollments}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3">
                    <p className="text-slate-500">SV giữ nguyên phân công</p>
                    <p className="mt-1 text-lg font-bold tabular-nums">
                      {previewData.summary.fixed_count}
                    </p>
                  </div>
                  <div className="rounded-lg border border-indigo-200 dark:border-indigo-900 bg-indigo-50/50 dark:bg-indigo-950/30 p-3">
                    <p className="text-indigo-700 dark:text-indigo-300">SV sẽ phân công mới</p>
                    <p className="mt-1 text-lg font-bold text-indigo-700 dark:text-indigo-300 tabular-nums">
                      {previewData.summary.assigned_count}
                    </p>
                  </div>
                  <div
                    className={`rounded-lg border p-3 ${
                      previewData.summary.unassigned_count > 0
                        ? 'border-rose-300 bg-rose-50 dark:border-rose-900 dark:bg-rose-950/30'
                        : 'border-slate-200 dark:border-slate-800'
                    }`}
                  >
                    <p className="text-slate-500">SV thiếu chỉ tiêu</p>
                    <p className="mt-1 text-lg font-bold tabular-nums">
                      {previewData.summary.unassigned_count}
                    </p>
                  </div>
                </div>

                {previewData.unassigned.length > 0 && (
                  <div className="rounded-xl border border-amber-300 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 p-3.5 space-y-1.5 text-amber-900 dark:text-amber-200">
                    <p className="font-semibold flex items-center gap-1.5">
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                      Có {previewData.unassigned.length} sinh viên chưa đủ chỉ tiêu phân công:
                    </p>
                    <p>
                      {previewData.unassigned
                        .map((u) => `${u.student_name} (${u.student_code} - ${u.gpa_tier_label})`)
                        .join(', ')}
                      . Hãy tăng "Tối đa SV / 1 GVHD" hoặc chọn thêm GVHD tham gia.
                    </p>
                  </div>
                )}

                {hasOverCapacityOverride && (
                  <div className="rounded-xl border border-rose-300 dark:border-rose-800 bg-rose-50/80 dark:bg-rose-950/30 p-3 text-rose-700 dark:text-rose-300 font-medium">
                    Có giảng viên vượt quá trần hiệu lực sau khi bạn chỉnh tay. Vui lòng cân đối lại trước khi xác nhận lưu.
                  </div>
                )}

                {/* Advisor Distribution Table */}
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Phân bố tải và trình độ sinh viên theo từng GVHD
                  </h3>
                  <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                    <table className="w-full text-left border-collapse">
                      <thead className="bg-slate-50 dark:bg-slate-800/70 text-[11px] uppercase text-slate-500">
                        <tr>
                          <th className="px-3 py-2">GVHD</th>
                          <th className="px-3 py-2">Chuyên môn</th>
                          <th className="px-3 py-2 text-right">Đã có</th>
                          <th className="px-3 py-2 text-right">Mới chia</th>
                          <th className="px-3 py-2 text-right">Tổng / Trần</th>
                          <th className="px-3 py-2 text-center">Xuất sắc</th>
                          <th className="px-3 py-2 text-center">Giỏi</th>
                          <th className="px-3 py-2 text-center">Khá</th>
                          <th className="px-3 py-2 text-center">TB</th>
                          <th className="px-3 py-2 text-center">Yếu</th>
                          <th className="px-3 py-2 text-center">N/A</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {livePreviewAdvisors.map((a) => {
                          const over = !a.excluded && a.total_in_offering > a.effective_cap;
                          return (
                            <tr
                              key={a.advisor_id}
                              className={a.excluded ? 'opacity-50 bg-slate-50/50 dark:bg-slate-900/30' : ''}
                            >
                              <td className="px-3 py-2 font-medium">
                                {a.title ? `${a.title} ` : ''}
                                {a.full_name}
                                {a.excluded && (
                                  <span className="ml-1.5 rounded bg-slate-200 dark:bg-slate-700 px-1.5 py-0.5 text-[10px]">
                                    Loại trừ
                                  </span>
                                )}
                              </td>
                              <td className="px-3 py-2 text-slate-500 max-w-[200px] truncate">
                                {a.expertise || '—'}
                              </td>
                              <td className="px-3 py-2 text-right tabular-nums">{a.existing_count}</td>
                              <td className="px-3 py-2 text-right tabular-nums font-semibold text-indigo-600 dark:text-indigo-400">
                                +{a.assigned_new_count}
                              </td>
                              <td
                                className={`px-3 py-2 text-right tabular-nums font-semibold ${
                                  over ? 'text-rose-600 dark:text-rose-400' : ''
                                }`}
                              >
                                {a.total_in_offering} / {a.effective_cap}
                              </td>
                              <td className="px-3 py-2 text-center tabular-nums font-medium text-emerald-700 dark:text-emerald-300">
                                {a.tier_counts.EXCELLENT}
                              </td>
                              <td className="px-3 py-2 text-center tabular-nums font-medium text-indigo-700 dark:text-indigo-300">
                                {a.tier_counts.GOOD}
                              </td>
                              <td className="px-3 py-2 text-center tabular-nums font-medium text-sky-700 dark:text-sky-300">
                                {a.tier_counts.FAIR}
                              </td>
                              <td className="px-3 py-2 text-center tabular-nums">
                                {a.tier_counts.AVERAGE}
                              </td>
                              <td className="px-3 py-2 text-center tabular-nums">
                                {a.tier_counts.WEAK}
                              </td>
                              <td className="px-3 py-2 text-center tabular-nums text-slate-400">
                                {a.tier_counts.UNKNOWN}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Per-student proposals */}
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
                            <th className="px-3 py-2">CV & Kỹ năng trích xuất</th>
                            <th className="px-3 py-2">GVHD đề xuất (chỉnh tay)</th>
                            <th className="px-3 py-2">Lý do phân bổ</th>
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
                                <td className="px-3 py-2.5 align-top max-w-[240px] space-y-1">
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
                                        ? 'CV không trích được text'
                                        : 'Chưa nộp CV'}
                                  </span>
                                  {p.extracted_keywords.length > 0 && (
                                    <div className="flex flex-wrap gap-1">
                                      {p.extracted_keywords.slice(0, 5).map((kw) => (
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
                                <td className="px-3 py-2.5 align-top min-w-[200px]">
                                  <Select
                                    value={selectedAdvId}
                                    onChange={(e) =>
                                      setPreviewOverrides((prev) => ({
                                        ...prev,
                                        [p.enrollment_id]: e.target.value,
                                      }))
                                    }
                                  >
                                    {previewData.advisor_summaries
                                      .filter((a) => !a.excluded)
                                      .map((a) => (
                                        <option key={a.advisor_id} value={a.advisor_id}>
                                          {a.title ? `${a.title} ` : ''}
                                          {a.full_name}
                                        </option>
                                      ))}
                                  </Select>
                                </td>
                                <td className="px-3 py-2.5 align-top text-slate-600 dark:text-slate-300 max-w-[260px]">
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

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-200 dark:border-slate-800 px-6 py-3.5">
              <Button
                type="button"
                variant="outline"
                disabled={commitAutoMutation.isPending}
                onClick={() => setPreviewData(null)}
              >
                Hủy
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={commitAutoMutation.isPending}
                loading={previewAutoMutation.isPending}
                onClick={() => previewAutoMutation.mutate()}
              >
                Chạy lại xem trước
              </Button>
              <Button
                type="button"
                disabled={
                  !previewData || previewData.proposals.length === 0 || hasOverCapacityOverride
                }
                loading={commitAutoMutation.isPending}
                onClick={() => commitAutoMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                Xác nhận áp dụng phân công ({previewData?.proposals.length ?? 0} SV)
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {/* Single Enrollment Drawer */}
      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Phân công GVHD: ${selected?.student_name ?? ''}`}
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
                      {a.title} {a.full_name} ({a.current_supervisions ?? 0}/{a.max_supervisions ?? '∞'})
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
            ? `Hạn mức: ${advisorDetail.current_supervisions ?? 0} / ${advisorDetail.max_supervisions ?? 'Không giới hạn'} SV`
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
