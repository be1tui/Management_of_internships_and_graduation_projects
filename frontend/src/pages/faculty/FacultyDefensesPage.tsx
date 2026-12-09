import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CalendarDays, FileText, Gavel, Plus, Trash2 } from 'lucide-react';
import { defensesApi } from '../../features/defenses/api';
import { PanelBindingButton } from '../../features/similarity/RoleSimilarity';
import { thesesApi } from '../../features/theses/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { findDefenseScheduleConflicts } from '../../lib/business-rules';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { DefenseSchedule } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { OfferingFilterBar, useOfferingFilter } from '../../components/common/OfferingFilterBar';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { OfficialDefenseMinutesModal } from '../../components/print/OfficialDefenseMinutesModal';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';

export function FacultyDefensesPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const {
    offeringId: filterOfferingId,
    setOfferingId: setFilterOfferingId,
    includeArchived,
    setIncludeArchived,
    offerings,
    isReadOnly,
  } = useOfferingFilter();

  const scopeExtra = {
    offering_id: filterOfferingId || undefined,
    include_archived: includeArchived || undefined,
  };

  const { data: panels = [] } = useQuery({
    queryKey: ['defense-panels', filterOfferingId, includeArchived],
    queryFn: () => defensesApi.listPanels(scopeExtra),
  });
  const { data: schedules = [] } = useQuery({
    queryKey: ['defense-schedules', 'faculty', filterOfferingId, includeArchived],
    queryFn: () => defensesApi.listSchedules('faculty', scopeExtra),
  });
  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'faculty', filterOfferingId, includeArchived],
    queryFn: () => thesesApi.listAssignments('faculty', scopeExtra),
  });
  const { data: panelStaff = [] } = useQuery({
    queryKey: ['thesis-staff', 'PANEL'],
    queryFn: () => thesesApi.listStaffByRole('PANEL'),
  });
  const { data: reviewBoard = [] } = useQuery({
    queryKey: ['faculty-review-board', filterOfferingId, includeArchived],
    queryFn: () => thesesApi.getFacultyReviewBoard(filterOfferingId || undefined, includeArchived),
  });

  // Panel form (3 to 5 members, roles: CHAIR / SECRETARY / REVIEWER / MEMBER)
  const [panelOfferingId, setPanelOfferingId] = useState('');
  const [panelName, setPanelName] = useState('Hội đồng CNTT 02');
  const [panelLocation, setPanelLocation] = useState('B1-304');
  const [panelSessionAt, setPanelSessionAt] = useState('2026-06-21T08:00');
  const [memberRows, setMemberRows] = useState<
    Array<{ staff_id: string; role: 'CHAIR' | 'SECRETARY' | 'REVIEWER' | 'MEMBER' }>
  >([
    { staff_id: '', role: 'CHAIR' },
    { staff_id: '', role: 'SECRETARY' },
    { staff_id: '', role: 'REVIEWER' },
  ]);

  const effOfferingId = filterOfferingId || panelOfferingId || offerings[0]?.id || '';
  const resolvedMembers = useMemo(
    () =>
      memberRows.map((row, idx) => ({
        role: row.role,
        staff_id: row.staff_id || panelStaff[idx]?.id || panelStaff[0]?.id || '',
      })),
    [memberRows, panelStaff],
  );
  const hasDuplicatePanelStaff = useMemo(() => {
    const ids = resolvedMembers.map((m) => m.staff_id).filter(Boolean);
    return new Set(ids).size !== ids.length;
  }, [resolvedMembers]);

  // Schedule form (only assignments READY at Hard Gate 1)
  const readyAssignments = useMemo(
    () => assignments.filter((a) => a.defense_eligibility === 'READY'),
    [assignments],
  );
  const [panelId, setPanelId] = useState('');
  const [assignmentId, setAssignmentId] = useState('');
  const [room, setRoom] = useState('B1-302');
  const [startAt, setStartAt] = useState('2026-06-20T09:00');
  const [endAt, setEndAt] = useState('2026-06-20T10:00');

  const [rescheduleTarget, setRescheduleTarget] = useState<DefenseSchedule | null>(null);
  const [minutesScheduleId, setMinutesScheduleId] = useState<string | null>(null);

  const effPanelId = panelId || panels[0]?.id || '';
  const effAssignmentId = assignmentId || readyAssignments[0]?.id || '';

  const liveConflicts = useMemo(() => {
    const p = panels.find((x) => x.id === effPanelId);
    const a = readyAssignments.find((x) => x.id === effAssignmentId);
    if (!p || !a || !startAt || !endAt) return [];
    const revByAssignment = new Map(reviewBoard.map((r) => [r.id, r.reviewer_id ?? undefined]));
    const enrichedSchedules = schedules.map((s) => {
      const sp = panels.find((px) => px.id === s.panel_id);
      return {
        ...s,
        reviewer_id:
          (s as DefenseSchedule & { reviewer_id?: string | null }).reviewer_id ??
          revByAssignment.get(s.assignment_id),
        panel_staff_ids: sp?.members.map((m) => m.staff_id) ?? [],
      };
    });
    return findDefenseScheduleConflicts(
      {
        panel_id: p.id,
        assignment_id: a.id,
        student_id: a.student_id,
        advisor_id: a.advisor_id,
        reviewer_id: revByAssignment.get(a.id),
        room,
        start_at: new Date(startAt).toISOString(),
        end_at: new Date(endAt).toISOString(),
        panel_staff_ids: p.members.map((m) => m.staff_id),
      },
      enrichedSchedules,
    );
  }, [panels, readyAssignments, reviewBoard, schedules, effPanelId, effAssignmentId, room, startAt, endAt]);

  const createPanelMutation = useMutation({
    mutationFn: () =>
      defensesApi.createPanel({
        offering_id: effOfferingId || undefined,
        name: panelName,
        location: panelLocation,
        session_at: new Date(panelSessionAt).toISOString(),
        member_ids: resolvedMembers,
      }),
    onSuccess: () => {
      toast({ title: 'Đã thành lập Hội đồng bảo vệ mới', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['defense-panels'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const createScheduleMutation = useMutation({
    mutationFn: () =>
      defensesApi.createSchedule({
        panel_id: effPanelId,
        assignment_id: effAssignmentId,
        start_at: new Date(startAt).toISOString(),
        end_at: new Date(endAt).toISOString(),
        room,
      }),
    onSuccess: () => {
      toast({ title: 'Đã xếp lịch bảo vệ không xung đột', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['defense-schedules'] });
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || 'Xung đột lịch bảo vệ.';
      toast({ title: 'Không thể xếp lịch', description: msg, variant: 'error' });
    },
  });

  const rescheduleMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      defensesApi.reschedule(id, { status: 'POSTPONED', reason }),
    onSuccess: () => {
      toast({ title: 'Đã cập nhật hoãn lịch bảo vệ', variant: 'success' });
      setRescheduleTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['defense-schedules'] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hội đồng & Xếp lịch bảo vệ ĐATN"
        description="Kiểm tra xung đột thời gian nửa mở [start, end) cho phòng, sinh viên, thành viên hội đồng và GVHD."
      />

      <OfferingFilterBar
        offeringId={filterOfferingId}
        onOfferingChange={setFilterOfferingId}
        includeArchived={includeArchived}
        onIncludeArchivedChange={setIncludeArchived}
        offerings={offerings}
        isReadOnly={isReadOnly}
      />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Gavel className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-sm font-semibold">Thành lập Hội đồng bảo vệ</h2>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <FormField label="Đợt học phần">
              <Select
                value={effOfferingId}
                disabled={Boolean(filterOfferingId)}
                onChange={(e) => setPanelOfferingId(e.target.value)}
              >
                {offerings.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <FormField label="Tên hội đồng">
                <Input value={panelName} onChange={(e) => setPanelName(e.target.value)} />
              </FormField>
              <FormField label="Phòng">
                <Input value={panelLocation} onChange={(e) => setPanelLocation(e.target.value)} />
              </FormField>
              <FormField label="Ngày họp">
                <Input
                  type="datetime-local"
                  value={panelSessionAt}
                  onChange={(e) => setPanelSessionAt(e.target.value)}
                />
              </FormField>
            </div>
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-700 dark:text-slate-200">
                  Thành viên hội đồng ({resolvedMembers.length}/5 · Tối thiểu 3)
                </span>
                {memberRows.length < 5 && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      setMemberRows((prev) => [
                        ...prev,
                        { staff_id: panelStaff[prev.length]?.id ?? '', role: 'MEMBER' },
                      ])
                    }
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Thêm ủy viên
                  </Button>
                )}
              </div>
              {resolvedMembers.map((m, idx) => (
                <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                  <div className="col-span-4">
                    <Select
                      value={m.role}
                      onChange={(e) => {
                        const nextRole = e.target.value as
                          | 'CHAIR'
                          | 'SECRETARY'
                          | 'REVIEWER'
                          | 'MEMBER';
                        setMemberRows((prev) =>
                          prev.map((row, i) => (i === idx ? { ...row, role: nextRole } : row)),
                        );
                      }}
                    >
                      <option value="CHAIR">Chủ tịch HĐ</option>
                      <option value="SECRETARY">Thư ký</option>
                      <option value="REVIEWER">Ủy viên - Phản biện</option>
                      <option value="MEMBER">Ủy viên</option>
                    </Select>
                  </div>
                  <div className={memberRows.length > 3 ? 'col-span-7' : 'col-span-8'}>
                    <Select
                      value={m.staff_id}
                      onChange={(e) => {
                        const nextStaff = e.target.value;
                        setMemberRows((prev) =>
                          prev.map((row, i) => (i === idx ? { ...row, staff_id: nextStaff } : row)),
                        );
                      }}
                    >
                      <option value="">Chọn giảng viên có vai trò PANEL</option>
                      {panelStaff.map((st) => (
                        <option key={st.id} value={st.id}>
                          {st.full_name} ({st.staff_code})
                        </option>
                      ))}
                    </Select>
                  </div>
                  {memberRows.length > 3 && (
                    <div className="col-span-1 flex justify-end">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        aria-label="Xóa thành viên"
                        onClick={() =>
                          setMemberRows((prev) => prev.filter((_, i) => i !== idx))
                        }
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                      </Button>
                    </div>
                  )}
                </div>
              ))}
              {hasDuplicatePanelStaff && (
                <p className="text-xs text-rose-600 dark:text-rose-400">
                  Mỗi thành viên hội đồng phải là một giảng viên khác nhau.
                </p>
              )}
            </div>
            <Button
              size="sm"
              disabled={
                isReadOnly ||
                !effOfferingId ||
                resolvedMembers.length < 3 ||
                resolvedMembers.some((m) => !m.staff_id) ||
                hasDuplicatePanelStaff
              }
              loading={createPanelMutation.isPending}
              onClick={() => createPanelMutation.mutate()}
            >
              <Plus className="h-3.5 w-3.5" />
              Tạo hội đồng
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <CalendarDays className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-sm font-semibold">Xếp lịch bảo vệ sinh viên</h2>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <FormField label="Chọn Hội đồng">
                <Select value={effPanelId} onChange={(e) => setPanelId(e.target.value)}>
                  {panels.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.location})
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField label="Sinh viên & Đề tài (Đã qua Cổng READY)">
                <Select value={effAssignmentId} onChange={(e) => setAssignmentId(e.target.value)}>
                  {readyAssignments.length === 0 ? (
                    <option value="">Chưa có đề tài nào đạt Cổng READY</option>
                  ) : (
                    readyAssignments.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.student_name} ({a.student_code})
                      </option>
                    ))
                  )}
                </Select>
              </FormField>
              <FormField label="Phòng bảo vệ">
                <Input value={room} onChange={(e) => setRoom(e.target.value)} />
              </FormField>
              <FormField label="Bắt đầu">
                <Input
                  type="datetime-local"
                  value={startAt}
                  onChange={(e) => setStartAt(e.target.value)}
                />
              </FormField>
              <FormField label="Kết thúc">
                <Input
                  type="datetime-local"
                  value={endAt}
                  onChange={(e) => setEndAt(e.target.value)}
                />
              </FormField>
            </div>

            {liveConflicts.length > 0 && (
              <div className="rounded-lg border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/50 p-3 text-xs text-rose-700 dark:text-rose-300 space-y-1">
                <p className="font-semibold flex items-center gap-1.5">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  Phát hiện {liveConflicts.length} xung đột lịch:
                </p>
                {liveConflicts.map((c, idx) => (
                  <p key={idx}>• {c.message}</p>
                ))}
              </div>
            )}

            <Button
              size="sm"
              disabled={isReadOnly || liveConflicts.length > 0 || !effPanelId || !effAssignmentId}
              loading={createScheduleMutation.isPending}
              onClick={() => createScheduleMutation.mutate()}
            >
              Xác nhận xếp lịch
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Existing schedules */}
      <Card>
        <CardHeader>
          <h2 className="text-sm font-semibold">Danh sách phiên bảo vệ đã xếp ({schedules.length})</h2>
        </CardHeader>
        <CardContent className="space-y-3">
          {schedules.map((s) => (
            <div
              key={s.id}
              className="flex flex-col md:flex-row md:items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 text-xs"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold">
                    {s.student_name} ({s.student_code})
                  </span>
                  <StatusBadge status={s.status} />
                </div>
                <p className="text-slate-600 dark:text-slate-300">{s.topic_title}</p>
                <p className="text-slate-500 tabular-nums">
                  {s.panel_name} · Phòng {s.room} · {formatDateTimeVN(s.start_at)} –{' '}
                  {formatDateTimeVN(s.end_at)}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setMinutesScheduleId(s.id)}
                >
                  <FileText className="h-3.5 w-3.5" />
                  Biên bản Mẫu 17
                </Button>
                {s.status === 'SCHEDULED' && (
                  <>
                    <PanelBindingButton schedule={s} />
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={isReadOnly}
                      onClick={() => setRescheduleTarget(s)}
                    >
                      Hoãn / Đổi lịch
                    </Button>
                  </>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <OfficialDefenseMinutesModal
        scheduleId={minutesScheduleId}
        open={Boolean(minutesScheduleId)}
        onOpenChange={(o) => !o && setMinutesScheduleId(null)}
      />

      <ApprovalModal
        open={Boolean(rescheduleTarget)}
        onOpenChange={(o) => !o && setRescheduleTarget(null)}
        title="Hoãn phiên bảo vệ"
        description={`Sinh viên: ${rescheduleTarget?.student_name} (${rescheduleTarget?.room})`}
        confirmLabel="Xác nhận hoãn lịch"
        loading={rescheduleMutation.isPending}
        onSubmit={(reason) => {
          if (rescheduleTarget) {
            rescheduleMutation.mutate({ id: rescheduleTarget.id, reason });
          }
        }}
      />
    </div>
  );
}
