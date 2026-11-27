import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckSquare, UserCheck, Users } from 'lucide-react';
import { thesesApi, type FacultyEnrollmentRow } from '../../features/theses/api';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { FormField, Select } from '../../components/ui/input';

type FilterMode = 'ALL' | 'UNASSIGNED_ADVISOR' | 'UNASSIGNED_REVIEWER' | 'ASSIGNED_BOTH';

export function FacultyAdvisorsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [offeringFilter, setOfferingFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<FilterMode>('ALL');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkAdvisorId, setBulkAdvisorId] = useState<string>('');
  const [bulkReviewerId, setBulkReviewerId] = useState<string>('');

  const [selected, setSelected] = useState<FacultyEnrollmentRow | null>(null);
  const [nextAdvisorId, setNextAdvisorId] = useState<string>('');
  const [nextReviewerId, setNextReviewerId] = useState<string>('');

  const { data: enrollments = [] } = useQuery({
    queryKey: ['faculty-enrollments', offeringFilter],
    queryFn: () =>
      thesesApi.listFacultyEnrollments(offeringFilter === 'ALL' ? undefined : offeringFilter),
  });

  const { data: advisors = [] } = useQuery({
    queryKey: ['thesis-advisors'],
    queryFn: () => thesesApi.listAdvisors(),
  });

  const { data: reviewers = [] } = useQuery({
    queryKey: ['thesis-reviewers'],
    queryFn: () => thesesApi.listReviewers(),
  });

  const offerings = useMemo(() => {
    const map = new Map<string, string>();
    for (const e of enrollments) {
      if (!map.has(e.offering_id)) {
        map.set(e.offering_id, e.offering_name);
      }
    }
    return Array.from(map.entries()).map(([id, label]) => ({ id, label }));
  }, [enrollments]);

  const filteredEnrollments = useMemo(() => {
    return enrollments.filter((e) => {
      if (statusFilter === 'UNASSIGNED_ADVISOR') return !e.assigned_advisor_id;
      if (statusFilter === 'UNASSIGNED_REVIEWER') return !e.assigned_reviewer_id;
      if (statusFilter === 'ASSIGNED_BOTH') {
        return Boolean(e.assigned_advisor_id && e.assigned_reviewer_id);
      }
      return true;
    });
  }, [enrollments, statusFilter]);

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['faculty-enrollments'] });
    void queryClient.invalidateQueries({ queryKey: ['thesis-advisors'] });
    void queryClient.invalidateQueries({ queryKey: ['thesis-reviewers'] });
    void queryClient.invalidateQueries({ queryKey: ['thesis-assignments'] });
  };

  const assignSingleMutation = useMutation({
    mutationFn: (payload: { advisor_id?: string | null; reviewer_id?: string | null }) =>
      thesesApi.assignEnrollmentStaff(selected!.enrollment_id, payload),
    onSuccess: (updated) => {
      toast({ title: 'Đã cập nhật phân công giảng viên', variant: 'success' });
      setSelected(updated);
      setNextAdvisorId(updated.assigned_advisor_id ?? '');
      setNextReviewerId(updated.assigned_reviewer_id ?? '');
      invalidateAll();
    },
    onError: (err: Error) => {
      toast({ title: 'Không thể phân công', description: err.message, variant: 'error' });
    },
  });

  const bulkAssignMutation = useMutation({
    mutationFn: () => {
      if (selectedIds.length === 0) {
        throw new Error('Vui lòng chọn ít nhất 1 sinh viên.');
      }
      if (!bulkAdvisorId && !bulkReviewerId) {
        throw new Error('Vui lòng chọn GVHD hoặc GVPB để phân công hàng loạt.');
      }
      return thesesApi.bulkAssignEnrollmentStaff({
        enrollment_ids: selectedIds,
        advisor_id: bulkAdvisorId || undefined,
        reviewer_id: bulkReviewerId || undefined,
      });
    },
    onSuccess: (rows) => {
      toast({
        title: `Đã phân công hàng loạt cho ${rows.length} sinh viên`,
        variant: 'success',
      });
      setSelectedIds([]);
      invalidateAll();
    },
    onError: (err: Error) => {
      toast({ title: 'Lỗi phân công hàng loạt', description: err.message, variant: 'error' });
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
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.student_name}</p>
          <p className="text-xs text-slate-500">
            {r.student_code} {r.class_code ? `· ${r.class_code}` : ''} · {r.offering_name}
          </p>
        </div>
      ),
    },
    {
      key: 'advisor_name',
      header: 'GVHD (Khoa phân công)',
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
      key: 'reviewer_name',
      header: 'GVPB (Độc lập)',
      sortable: true,
      render: (r) =>
        r.reviewer_name ? (
          <span className="text-xs font-medium text-slate-900 dark:text-slate-100">
            {r.reviewer_title ? `${r.reviewer_title} ` : ''}
            {r.reviewer_name}
          </span>
        ) : (
          <span className="text-xs text-slate-400">Chưa phân công</span>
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
            const defaultRev = reviewers.find((rv) => rv.user_id !== r.assigned_advisor_id);
            setNextReviewerId(r.assigned_reviewer_id ?? defaultRev?.user_id ?? '');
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
        title="Phân công Giảng viên hướng dẫn & Phản biện"
        description="Khoa phân công GVHD và GVPB (khác GVHD) cho sinh viên ngay từ đầu đợt để sinh viên biết GVHD của mình trước khi đề xuất đề tài."
      />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {advisors.map((a) => (
          <div
            key={a.user_id}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs space-y-1"
          >
            <p className="font-semibold text-sm text-slate-900 dark:text-slate-100">
              {a.title} {a.full_name}
            </p>
            <p className="text-slate-500">{a.expertise}</p>
            <p className="font-medium text-indigo-600 dark:text-indigo-400 tabular-nums">
              Đang hướng dẫn: {a.current_supervisions ?? 0} / {a.max_supervisions ?? 10} SV
            </p>
          </div>
        ))}
      </div>

      {/* Filters & Bulk Assign Bar */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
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
              <option value="UNASSIGNED_REVIEWER">Chưa có GVPB</option>
              <option value="ASSIGNED_BOTH">Đã đủ GVHD & GVPB</option>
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
              <option value="">-- Giữ nguyên / Không đổi --</option>
              {advisors.map((a) => (
                <option key={a.user_id} value={a.user_id}>
                  {a.title} {a.full_name} ({a.current_supervisions ?? 0}/{a.max_supervisions ?? 10})
                </option>
              ))}
            </Select>
          </FormField>

          <FormField label="Phân công hàng loạt GVPB">
            <Select value={bulkReviewerId} onChange={(e) => setBulkReviewerId(e.target.value)}>
              <option value="">-- Giữ nguyên / Không đổi --</option>
              {reviewers
                .filter((rv) => rv.user_id !== bulkAdvisorId)
                .map((rv) => (
                  <option key={rv.user_id} value={rv.user_id}>
                    {rv.title} {rv.full_name}
                  </option>
                ))}
            </Select>
          </FormField>

          <div className="flex items-end">
            <Button
              disabled={selectedIds.length === 0 || (!bulkAdvisorId && !bulkReviewerId)}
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
        searchPlaceholder="Tìm sinh viên, mã SV, GVHD, GVPB, đề tài..."
      />

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Phân công GV: ${selected?.student_name ?? ''}`}
        subtitle={
          selected
            ? `${selected.student_code} · ${selected.offering_name}`
            : undefined
        }
      >
        {selected && (
          <div className="space-y-6">
            <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
              <h3 className="text-sm font-semibold">1. Phân công Giảng viên hướng dẫn (GVHD)</h3>
              <FormField label="Chọn GVHD">
                <Select
                  value={nextAdvisorId}
                  onChange={(e) => setNextAdvisorId(e.target.value)}
                >
                  <option value="">-- Chọn GVHD --</option>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.title} {a.full_name} ({a.current_supervisions ?? 0}/{a.max_supervisions ?? 10})
                    </option>
                  ))}
                </Select>
              </FormField>
              <Button
                size="sm"
                disabled={!nextAdvisorId}
                loading={assignSingleMutation.isPending}
                onClick={() => assignSingleMutation.mutate({ advisor_id: nextAdvisorId })}
              >
                Lưu GVHD
              </Button>
            </div>

            <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
              <h3 className="text-sm font-semibold">2. Phân công Giảng viên phản biện độc lập (GVPB)</h3>
              <p className="text-xs text-slate-500">
                Quy tắc: Giảng viên phản biện không được trùng với Giảng viên hướng dẫn
                {selected.advisor_name ? ` (${selected.advisor_name})` : ''}.
              </p>
              <FormField label="Chọn Giảng viên phản biện">
                <Select
                  value={nextReviewerId}
                  onChange={(e) => setNextReviewerId(e.target.value)}
                >
                  <option value="">-- Chọn GVPB --</option>
                  {reviewers
                    .filter((rv) => rv.user_id !== (selected.assigned_advisor_id ?? nextAdvisorId))
                    .map((rv) => (
                      <option key={rv.user_id} value={rv.user_id}>
                        {rv.title} {rv.full_name}
                      </option>
                    ))}
                </Select>
              </FormField>
              <Button
                size="sm"
                disabled={!nextReviewerId}
                loading={assignSingleMutation.isPending}
                onClick={() => assignSingleMutation.mutate({ reviewer_id: nextReviewerId })}
              >
                Lưu GVPB
              </Button>
            </div>
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
