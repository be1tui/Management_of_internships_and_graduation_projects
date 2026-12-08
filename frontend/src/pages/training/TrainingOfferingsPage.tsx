import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import { ArrowRight, Calendar, Eye, Pencil, Plus, RotateCcw, X } from 'lucide-react';
import { gradesApi } from '../../features/grades/api';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { EmptyState } from '../../components/common/EmptyState';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';
import type { CourseOffering } from '../../types';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { extractApiErrorMessage } from '../../lib/api-client';
import { AcademicCatalogPanel } from './AcademicCatalogPanel';
import {
  ALL_ACADEMIC_YEARS,
  ALL_FACULTIES,
  ALL_OFFERING_STATUSES,
  ALL_OFFERINGS_IN_VIEW,
  countOfferingsByYear,
  extractAcademicYears,
  filterEnrollmentsForView,
  filterOfferings,
  resolveCreatedOfferingYear,
  resolveDefaultAcademicYear,
  resolveSelectedOfferingId,
  sortTermsForAcademicYear,
} from './offering-view-utils';

const NEXT_STATUS: Partial<Record<CourseOffering['status'], CourseOffering['status']>> = {
  DRAFT: 'OPEN',
  OPEN: 'ACTIVE',
  ACTIVE: 'CLOSED',
  CLOSED: 'ARCHIVED',
};

const NEXT_STATUS_LABEL: Partial<Record<CourseOffering['status'], string>> = {
  DRAFT: 'Mở đăng ký',
  OPEN: 'Kích hoạt đợt',
  ACTIVE: 'Đóng đợt',
  CLOSED: 'Lưu trữ',
};

const LIFECYCLE_STEPS: Array<{ status: CourseOffering['status']; label: string }> = [
  { status: 'DRAFT', label: 'Nháp' },
  { status: 'OPEN', label: 'Mở ĐK' },
  { status: 'ACTIVE', label: 'Đang chạy' },
  { status: 'CLOSED', label: 'Đã đóng' },
  { status: 'ARCHIVED', label: 'Lưu trữ' },
];

export function TrainingOfferingsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selectedYear, setSelectedYear] = useState<string | null>(null);
  const [facultyFilter, setFacultyFilter] = useState<string>(ALL_FACULTIES);
  const [statusFilter, setStatusFilter] = useState<string>(ALL_OFFERING_STATUSES);
  const [selectedEnrollmentOfferingId, setSelectedEnrollmentOfferingId] =
    useState<string>(ALL_OFFERINGS_IN_VIEW);
  const [termId, setTermId] = useState('');
  const [showCatalog, setShowCatalog] = useState(false);
  const [facultyId, setFacultyId] = useState('');
  const [transitionTarget, setTransitionTarget] = useState<CourseOffering | null>(null);
  const [detailTarget, setDetailTarget] = useState<CourseOffering | null>(null);
  const [editTarget, setEditTarget] = useState<CourseOffering | null>(null);
  const [editName, setEditName] = useState('');
  const [editStartAt, setEditStartAt] = useState('');
  const [editEndAt, setEditEndAt] = useState('');
  const [editDeadline, setEditDeadline] = useState('');
  const [editInternshipDeadline, setEditInternshipDeadline] = useState('');
  const [editThesisDeadline, setEditThesisDeadline] = useState('');
  const [editReserveHours, setEditReserveHours] = useState('72');
  const [editReviewerRequired, setEditReviewerRequired] = useState(true);
  const [editReason, setEditReason] = useState('');

  const { data: catalog } = useQuery({
    queryKey: ['academic-catalog'],
    queryFn: () => gradesApi.getAcademicCatalog(),
  });

  const transitionMutation = useMutation({
    mutationFn: (reason: string) =>
      gradesApi.transitionOffering(
        transitionTarget!.id,
        transitionTarget!.status,
        NEXT_STATUS[transitionTarget!.status]!,
        reason,
      ),
    onSuccess: () => {
      setTransitionTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });
      toast({ title: 'Đã cập nhật trạng thái đợt', variant: 'success' });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const [openCreate, setOpenCreate] = useState(false);
  const [name, setName] = useState('');
  const [startAt, setStartAt] = useState('');
  const [endAt, setEndAt] = useState('');
  const [deadline, setDeadline] = useState('');

  const { data } = useQuery({
    queryKey: ['academic-offerings'],
    queryFn: () => gradesApi.getAcademicOfferings(),
  });

  const offerings = data?.offerings ?? [];
  const terms = useMemo(
    () => catalog?.terms ?? data?.terms ?? [],
    [catalog?.terms, data?.terms],
  );

  const academicYears = useMemo(
    () => extractAcademicYears(offerings, terms),
    [offerings, terms],
  );
  const defaultAcademicYear = useMemo(
    () => resolveDefaultAcademicYear(offerings, terms),
    [offerings, terms],
  );
  const activeYear = useMemo(() => {
    if (selectedYear === null) {
      return defaultAcademicYear;
    }
    if (
      selectedYear !== ALL_ACADEMIC_YEARS &&
      academicYears.length > 0 &&
      !academicYears.includes(selectedYear)
    ) {
      return defaultAcademicYear;
    }
    return selectedYear;
  }, [selectedYear, defaultAcademicYear, academicYears]);

  const yearCounts = useMemo(() => countOfferingsByYear(offerings), [offerings]);

  const facultyOptions = useMemo(() => {
    const map = new Map<string, string>();
    for (const f of catalog?.faculties ?? []) {
      map.set(f.id, f.name);
    }
    for (const o of offerings) {
      if (!map.has(o.faculty_id)) {
        map.set(o.faculty_id, o.faculty_name);
      }
    }
    return Array.from(map.entries())
      .map(([id, facultyName]) => ({ id, name: facultyName }))
      .sort((a, b) => a.name.localeCompare(b.name, 'vi'));
  }, [catalog?.faculties, offerings]);

  const filteredOfferings = useMemo(
    () =>
      filterOfferings(offerings, {
        academicYear: activeYear,
        facultyId: facultyFilter,
        status: statusFilter,
      }),
    [offerings, activeYear, facultyFilter, statusFilter],
  );

  const resolvedEnrollmentOfferingId = useMemo(
    () => resolveSelectedOfferingId(selectedEnrollmentOfferingId, filteredOfferings),
    [selectedEnrollmentOfferingId, filteredOfferings],
  );

  const sortedCreateTerms = useMemo(
    () => sortTermsForAcademicYear(catalog?.terms ?? [], activeYear),
    [catalog?.terms, activeYear],
  );

  const hasNonDefaultFilters =
    facultyFilter !== ALL_FACULTIES ||
    statusFilter !== ALL_OFFERING_STATUSES ||
    activeYear !== defaultAcademicYear;

  const effectiveEnrollmentOfferingId =
    resolvedEnrollmentOfferingId !== ALL_OFFERINGS_IN_VIEW
      ? resolvedEnrollmentOfferingId
      : filteredOfferings.length === 1
        ? filteredOfferings[0].id
        : undefined;

  const { data: enrollments = [] } = useQuery({
    queryKey: ['academic-enrollments', effectiveEnrollmentOfferingId ?? 'ALL'],
    queryFn: () =>
      gradesApi.listEnrollments({
        offering_id: effectiveEnrollmentOfferingId,
        page_size: 100,
      }),
  });

  const visibleEnrollments = useMemo(
    () => filterEnrollmentsForView(enrollments, filteredOfferings, resolvedEnrollmentOfferingId),
    [enrollments, filteredOfferings, resolvedEnrollmentOfferingId],
  );

  const { data: detailEnrollments = [] } = useQuery({
    queryKey: ['academic-enrollments', 'detail', detailTarget?.id],
    queryFn: () =>
      gradesApi.listEnrollments({
        offering_id: detailTarget!.id,
        page_size: 100,
      }),
    enabled: Boolean(detailTarget),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      gradesApi.createOffering({
        term_id: termId,
        faculty_id: facultyId,
        name,
        start_at: new Date(startAt).toISOString(),
        end_at: new Date(endAt).toISOString(),
        enrollment_deadline: new Date(deadline).toISOString(),
      }),
    onSuccess: (created) => {
      toast({ title: 'Đã tạo bản nháp đợt học phần', variant: 'success' });
      const createdYear = resolveCreatedOfferingYear(created.term_id || termId, terms);
      if (createdYear && activeYear !== ALL_ACADEMIC_YEARS && activeYear !== createdYear) {
        setSelectedYear(createdYear);
      }
      if (facultyFilter !== ALL_FACULTIES && facultyFilter !== (created.faculty_id || facultyId)) {
        setFacultyFilter(ALL_FACULTIES);
      }
      if (statusFilter !== ALL_OFFERING_STATUSES && statusFilter !== 'DRAFT') {
        setStatusFilter(ALL_OFFERING_STATUSES);
      }
      setOpenCreate(false);
      setName('');
      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });
      void queryClient.invalidateQueries({ queryKey: ['academic-enrollments'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      gradesApi.updateOffering(editTarget!.id, {
        name: editName.trim(),
        start_at: new Date(editStartAt).toISOString(),
        end_at: new Date(editEndAt).toISOString(),
        enrollment_deadline: new Date(editDeadline).toISOString(),
        internship_submission_deadline: editInternshipDeadline
          ? new Date(editInternshipDeadline).toISOString()
          : null,
        thesis_submission_deadline: editThesisDeadline
          ? new Date(editThesisDeadline).toISOString()
          : null,
        offer_reservation_hours: Number(editReserveHours) || 72,
        reviewer_required: editReviewerRequired,
        reason: editReason.trim(),
      }),
    onSuccess: () => {
      toast({ title: 'Đã cập nhật thông tin đợt học phần', variant: 'success' });
      setEditTarget(null);
      setEditReason('');
      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const openEdit = (offering: CourseOffering) => {
    setEditTarget(offering);
    setEditName(offering.name);
    setEditStartAt(offering.start_at.slice(0, 10));
    setEditEndAt(offering.end_at.slice(0, 10));
    setEditDeadline(offering.enrollment_deadline.slice(0, 10));
    setEditInternshipDeadline(
      offering.internship_submission_deadline
        ? offering.internship_submission_deadline.slice(0, 10)
        : '',
    );
    setEditThesisDeadline(
      offering.thesis_submission_deadline ? offering.thesis_submission_deadline.slice(0, 10) : '',
    );
    setEditReserveHours(String(offering.offer_reservation_hours));
    setEditReviewerRequired(offering.reviewer_required);
    setEditReason('');
  };

  const resetFilters = () => {
    setSelectedYear(null);
    setFacultyFilter(ALL_FACULTIES);
    setStatusFilter(ALL_OFFERING_STATUSES);
    setSelectedEnrollmentOfferingId(ALL_OFFERINGS_IN_VIEW);
  };

  const openCreateForActiveYear = () => {
    if (activeYear !== ALL_ACADEMIC_YEARS) {
      const preferredTerm = sortedCreateTerms.find(
        (t) => t.academic_year?.trim() === activeYear,
      );
      if (preferredTerm) {
        setTermId(preferredTerm.id);
      }
    }
    setOpenCreate(true);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Quản lý Đợt học phần tích hợp (12 tín chỉ)"
        description="Thiết lập học kỳ, thời hạn ghi danh và danh sách sinh viên đủ điều kiện tham gia học phần."
        actions={
          <>
            <Button variant="outline" onClick={() => setShowCatalog((value) => !value)}>
              Danh mục học vụ
            </Button>
            <Button onClick={() => setOpenCreate(true)}>
              <Plus className="h-4 w-4" />
              Mở đợt học phần mới
            </Button>
          </>
        }
      />

      {showCatalog && <AcademicCatalogPanel />}

      <Card>
        <CardContent className="space-y-3.5 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-200">
              <Calendar className="h-4 w-4 text-indigo-500" aria-hidden="true" />
              <span>Năm học</span>
            </div>
            <span className="text-xs font-medium text-slate-500 dark:text-slate-400 tabular-nums">
              Hiển thị {filteredOfferings.length} / {offerings.length} đợt
            </span>
          </div>

          <div
            className="flex flex-wrap items-center gap-2"
            role="group"
            aria-label="Chọn năm học"
          >
            <button
              type="button"
              aria-pressed={activeYear === ALL_ACADEMIC_YEARS}
              onClick={() => {
                setSelectedYear(ALL_ACADEMIC_YEARS);
                setSelectedEnrollmentOfferingId(ALL_OFFERINGS_IN_VIEW);
              }}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                activeYear === ALL_ACADEMIC_YEARS
                  ? 'border-indigo-600 bg-indigo-600 text-white shadow-sm'
                  : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-700 dark:text-slate-300 hover:border-indigo-300 hover:bg-slate-50 dark:hover:bg-slate-800/70'
              }`}
            >
              <span>Tất cả năm học</span>
              <span
                className={`rounded-full px-1.5 py-0.5 text-[11px] tabular-nums ${
                  activeYear === ALL_ACADEMIC_YEARS
                    ? 'bg-white/20 text-white'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                }`}
              >
                {offerings.length}
              </span>
            </button>
            {academicYears.map((year) => {
              const selected = activeYear === year;
              const count = yearCounts[year] ?? 0;
              return (
                <button
                  key={year}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => {
                    setSelectedYear(year);
                    setSelectedEnrollmentOfferingId(ALL_OFFERINGS_IN_VIEW);
                  }}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                    selected
                      ? 'border-indigo-600 bg-indigo-600 text-white shadow-sm'
                      : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-700 dark:text-slate-300 hover:border-indigo-300 hover:bg-slate-50 dark:hover:bg-slate-800/70'
                  }`}
                >
                  <span>{year}</span>
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[11px] tabular-nums ${
                      selected
                        ? 'bg-white/20 text-white'
                        : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 dark:border-slate-800/80 pt-3">
            <div className="w-full sm:w-64">
              <Select
                aria-label="Lọc theo khoa"
                value={facultyFilter}
                onChange={(e) => {
                  setFacultyFilter(e.target.value);
                  setSelectedEnrollmentOfferingId(ALL_OFFERINGS_IN_VIEW);
                }}
              >
                <option value={ALL_FACULTIES}>Tất cả khoa</option>
                {facultyOptions.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="w-full sm:w-52">
              <Select
                aria-label="Lọc theo trạng thái"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setSelectedEnrollmentOfferingId(ALL_OFFERINGS_IN_VIEW);
                }}
              >
                <option value={ALL_OFFERING_STATUSES}>Tất cả trạng thái</option>
                {LIFECYCLE_STEPS.map((step) => (
                  <option key={step.status} value={step.status}>
                    {step.label}
                  </option>
                ))}
              </Select>
            </div>
            {hasNonDefaultFilters && (
              <Button type="button" size="sm" variant="outline" onClick={resetFilters}>
                <RotateCcw className="h-3.5 w-3.5" />
                Đặt lại bộ lọc
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {filteredOfferings.length === 0 ? (
        <EmptyState
          title={
            offerings.length === 0
              ? 'Chưa có đợt học phần nào'
              : activeYear !== ALL_ACADEMIC_YEARS
                ? `Chưa có đợt học phần phù hợp trong năm học ${activeYear}`
                : 'Không có đợt học phần khớp bộ lọc'
          }
          description={
            offerings.length === 0
              ? 'Bắt đầu bằng cách mở đợt học phần tích hợp đầu tiên cho học kỳ hiện tại.'
              : 'Bạn có thể mở đợt học phần mới cho năm học này hoặc xem toàn bộ các đợt hiện có.'
          }
          action={
            <div className="flex flex-wrap items-center justify-center gap-2">
              {activeYear !== ALL_ACADEMIC_YEARS || offerings.length === 0 ? (
                <Button onClick={openCreateForActiveYear}>
                  <Plus className="h-4 w-4" />
                  {offerings.length === 0 ? 'Mở đợt học phần mới' : 'Mở đợt cho năm học này'}
                </Button>
              ) : null}
              {offerings.length > 0 && (
                <Button
                  variant="outline"
                  onClick={() => {
                    setSelectedYear(ALL_ACADEMIC_YEARS);
                    setFacultyFilter(ALL_FACULTIES);
                    setStatusFilter(ALL_OFFERING_STATUSES);
                  }}
                >
                  Xem tất cả đợt
                </Button>
              )}
            </div>
          }
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {filteredOfferings.map((o) => {
            const currentIdx = LIFECYCLE_STEPS.findIndex((s) => s.status === o.status);
            const canEdit = o.status !== 'CLOSED' && o.status !== 'ARCHIVED';
            return (
              <Card key={o.id} className="flex flex-col justify-between">
                <CardHeader>
                  <div>
                    <h2 className="text-base font-semibold">{o.name}</h2>
                    <p className="text-xs text-slate-500">
                      {o.academic_year} · Học kỳ {o.semester} · {o.faculty_name}
                    </p>
                  </div>
                  <StatusBadge status={o.status} />
                </CardHeader>
                <CardContent className="flex flex-1 flex-col justify-between gap-4 text-xs text-slate-600 dark:text-slate-300">
                  <div className="space-y-2">
                    <div className="grid grid-cols-5 gap-1 rounded-lg bg-slate-50 dark:bg-slate-950/60 p-1.5">
                      {LIFECYCLE_STEPS.map((step, idx) => {
                        const active = idx === currentIdx;
                        const passed = idx < currentIdx;
                        return (
                          <div
                            key={step.status}
                            className={`rounded px-1.5 py-1 text-center text-[11px] font-medium transition-colors ${
                              active
                                ? 'bg-indigo-600 text-white shadow-sm'
                                : passed
                                  ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                                  : 'text-slate-400 dark:text-slate-500'
                            }`}
                          >
                            {step.label}
                          </div>
                        );
                      })}
                    </div>
                    <p className="tabular-nums">
                      Thời gian: {formatDateVN(o.start_at)} – {formatDateVN(o.end_at)}
                    </p>
                    <p className="tabular-nums">
                      Hạn ghi danh: {formatDateVN(o.enrollment_deadline)} · Giữ chỗ Offer:{' '}
                      {o.offer_reservation_hours} giờ
                    </p>
                    <p className="tabular-nums">
                      Hạn nộp TT: {formatDateVN(o.internship_submission_deadline)} · Hạn nộp ĐATN:{' '}
                      {formatDateVN(o.thesis_submission_deadline)}
                    </p>
                    <p>Phản biện độc lập: {o.reviewer_required ? 'Bắt buộc' : 'Không bắt buộc'}</p>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 dark:border-slate-800 pt-3">
                    <div className="flex items-center gap-2">
                      <Button size="sm" variant="outline" onClick={() => setDetailTarget(o)}>
                        <Eye className="h-3.5 w-3.5" />
                        Chi tiết
                      </Button>
                      {canEdit && (
                        <Button size="sm" variant="outline" onClick={() => openEdit(o)}>
                          <Pencil className="h-3.5 w-3.5" />
                          Sửa
                        </Button>
                      )}
                    </div>
                    {NEXT_STATUS[o.status] && (
                      <Button size="sm" onClick={() => setTransitionTarget(o)}>
                        {NEXT_STATUS_LABEL[o.status]}
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <Card>
        <CardHeader className="flex-col items-stretch sm:flex-row sm:items-center">
          <div>
            <h2 className="text-sm font-semibold">
              Sinh viên đã ghi danh ({visibleEnrollments.length})
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {activeYear === ALL_ACADEMIC_YEARS
                ? 'Đang lọc theo tất cả năm học đang hiển thị'
                : `Đang đồng bộ theo năm học ${activeYear}`}
            </p>
          </div>
          <div className="w-full sm:w-72">
            <Select
              aria-label="Lọc sinh viên theo đợt học phần"
              value={resolvedEnrollmentOfferingId}
              onChange={(e) => setSelectedEnrollmentOfferingId(e.target.value)}
            >
              <option value={ALL_OFFERINGS_IN_VIEW}>
                Tất cả đợt đang hiển thị ({filteredOfferings.length})
              </option>
              {filteredOfferings.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} · {o.academic_year} HK{o.semester}
                </option>
              ))}
            </Select>
          </div>
        </CardHeader>
        <CardContent className="space-y-2">
          {visibleEnrollments.length === 0 ? (
            <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
              Chưa có sinh viên ghi danh trong phạm vi đợt học phần đang chọn.
            </p>
          ) : (
            visibleEnrollments.map((en) => (
              <div
                key={en.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-3.5 py-2.5 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100">
                    {en.student_name} ({en.student_code})
                  </p>
                  <p className="text-slate-500">
                    {en.offering_name} · Lớp {en.class_code} · Lần học #{en.attempt_no}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={en.eligibility_status} />
                  <StatusBadge status={en.status} />
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <ApprovalModal
        open={Boolean(transitionTarget)}
        onOpenChange={(open) => {
          if (!open) setTransitionTarget(null);
        }}
        title="Thay đổi trạng thái đợt học phần"
        description={
          transitionTarget
            ? `${transitionTarget.name}: ${transitionTarget.status} → ${NEXT_STATUS[transitionTarget.status]}`
            : ''
        }
        variant="primary"
        loading={transitionMutation.isPending}
        onSubmit={(reason) => transitionMutation.mutateAsync(reason).then(() => undefined)}
      />

      <Dialog.Root
        open={Boolean(detailTarget)}
        onOpenChange={(open) => {
          if (!open) setDetailTarget(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <Dialog.Title className="text-base font-semibold">
                  {detailTarget?.name}
                </Dialog.Title>
                <p className="text-xs text-slate-500">
                  {detailTarget?.academic_year} · Học kỳ {detailTarget?.semester} ·{' '}
                  {detailTarget?.faculty_name}
                </p>
              </div>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            {detailTarget && (
              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between rounded-lg bg-slate-50 dark:bg-slate-950/60 p-3">
                  <span className="text-slate-500">Trạng thái hiện tại</span>
                  <StatusBadge status={detailTarget.status} />
                </div>
                <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3">
                  <div>
                    <p className="text-slate-400">Bắt đầu</p>
                    <p className="font-medium tabular-nums">
                      {formatDateVN(detailTarget.start_at)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Kết thúc</p>
                    <p className="font-medium tabular-nums">{formatDateVN(detailTarget.end_at)}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">Hạn ghi danh</p>
                    <p className="font-medium tabular-nums">
                      {formatDateVN(detailTarget.enrollment_deadline)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Hạn nộp Thực tập</p>
                    <p className="font-medium tabular-nums">
                      {formatDateVN(detailTarget.internship_submission_deadline)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Hạn nộp ĐATN cuối kỳ</p>
                    <p className="font-medium tabular-nums">
                      {formatDateVN(detailTarget.thesis_submission_deadline)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Giữ chỗ Offer</p>
                    <p className="font-medium tabular-nums">
                      {detailTarget.offer_reservation_hours} giờ
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Sinh viên ghi danh</p>
                    <p className="font-medium tabular-nums">{detailEnrollments.length} sinh viên</p>
                  </div>
                </div>
                {detailEnrollments.length > 0 && (
                  <div className="max-h-40 overflow-y-auto space-y-1.5 rounded-lg border border-slate-200 dark:border-slate-800 p-2.5">
                    {detailEnrollments.map((en) => (
                      <div key={en.id} className="flex items-center justify-between text-xs">
                        <span>
                          {en.student_name} ({en.student_code}) · {en.class_code}
                        </span>
                        <StatusBadge status={en.status} />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <Dialog.Root
        open={Boolean(editTarget)}
        onOpenChange={(open) => {
          if (!open) setEditTarget(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <Dialog.Title className="text-base font-semibold">
                Chỉnh sửa đợt học phần
              </Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <div className="mt-4 space-y-3">
              <p className="text-xs text-slate-500">
                {editTarget?.faculty_name} · {editTarget?.academic_year} - HK{editTarget?.semester}
              </p>
              <FormField label="Tên đợt học phần" required>
                <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
              </FormField>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Ngày bắt đầu" required>
                  <Input
                    type="date"
                    value={editStartAt}
                    onChange={(e) => setEditStartAt(e.target.value)}
                  />
                </FormField>
                <FormField label="Ngày kết thúc" required>
                  <Input
                    type="date"
                    value={editEndAt}
                    onChange={(e) => setEditEndAt(e.target.value)}
                  />
                </FormField>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Hạn ghi danh" required>
                  <Input
                    type="date"
                    value={editDeadline}
                    onChange={(e) => setEditDeadline(e.target.value)}
                  />
                </FormField>
                <FormField label="Giữ chỗ Offer (giờ)" required>
                  <Input
                    type="number"
                    min={1}
                    value={editReserveHours}
                    onChange={(e) => setEditReserveHours(e.target.value)}
                  />
                </FormField>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Hạn nộp Thực tập">
                  <Input
                    type="date"
                    value={editInternshipDeadline}
                    onChange={(e) => setEditInternshipDeadline(e.target.value)}
                  />
                </FormField>
                <FormField label="Hạn nộp ĐATN cuối kỳ">
                  <Input
                    type="date"
                    value={editThesisDeadline}
                    onChange={(e) => setEditThesisDeadline(e.target.value)}
                  />
                </FormField>
              </div>
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={editReviewerRequired}
                  disabled={editTarget?.status === 'ACTIVE'}
                  onChange={(e) => setEditReviewerRequired(e.target.checked)}
                />
                Bắt buộc phản biện độc lập
                {editTarget?.status === 'ACTIVE' && (
                  <span className="text-slate-400">(khóa khi đang ACTIVE)</span>
                )}
              </label>
              <FormField label="Lý do chỉnh sửa (tối thiểu 5 ký tự)" required>
                <Input
                  value={editReason}
                  placeholder="VD: Gia hạn thời gian ghi danh cho sinh viên"
                  onChange={(e) => setEditReason(e.target.value)}
                />
              </FormField>
              <div className="flex justify-end gap-2 pt-2">
                <Dialog.Close asChild>
                  <Button variant="outline">Hủy</Button>
                </Dialog.Close>
                <Button
                  disabled={
                    !editName.trim() ||
                    !editStartAt ||
                    !editEndAt ||
                    !editDeadline ||
                    editReason.trim().length < 5
                  }
                  loading={updateMutation.isPending}
                  onClick={() => updateMutation.mutate()}
                >
                  Lưu thay đổi
                </Button>
              </div>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <Dialog.Root open={openCreate} onOpenChange={setOpenCreate}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <Dialog.Title className="text-base font-semibold">Mở đợt học phần mới</Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <div className="mt-4 space-y-3">
              <FormField label="Khoa" required>
                <Select value={facultyId} onChange={(e) => setFacultyId(e.target.value)}>
                  <option value="">Chọn khoa</option>
                  {catalog?.faculties.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField label="Học kỳ" required>
                <Select value={termId} onChange={(e) => setTermId(e.target.value)}>
                  <option value="">Chọn học kỳ</option>
                  {sortedCreateTerms.map((term) => (
                    <option key={term.id} value={term.id}>
                      {term.academic_year} - HK{term.semester}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField label="Tên đợt học phần" required>
                <Input value={name} onChange={(e) => setName(e.target.value)} />
              </FormField>
              <FormField label="Ngày bắt đầu">
                <Input type="date" value={startAt} onChange={(e) => setStartAt(e.target.value)} />
              </FormField>
              <FormField label="Ngày kết thúc">
                <Input type="date" value={endAt} onChange={(e) => setEndAt(e.target.value)} />
              </FormField>
              <FormField label="Hạn ghi danh">
                <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
              </FormField>
              <div className="flex justify-end gap-2 pt-2">
                <Dialog.Close asChild>
                  <Button variant="outline">Hủy</Button>
                </Dialog.Close>
                <Button
                  disabled={!facultyId || !termId || !name.trim() || !startAt || !endAt || !deadline}
                  loading={createMutation.isPending}
                  onClick={() => createMutation.mutate()}
                >
                  Tạo đợt học phần
                </Button>
              </div>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
