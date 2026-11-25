import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CalendarDays, Gavel, Plus } from 'lucide-react';
import { defensesApi } from '../../features/defenses/api';
import { PanelBindingButton } from '../../features/similarity/RoleSimilarity';
import { thesesApi } from '../../features/theses/api';
import { findDefenseScheduleConflicts } from '../../lib/business-rules';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { DefenseSchedule } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';

export function FacultyDefensesPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data: panels = [] } = useQuery({
    queryKey: ['defense-panels'],
    queryFn: () => defensesApi.listPanels(),
  });
  const { data: schedules = [] } = useQuery({
    queryKey: ['defense-schedules', 'faculty'],
    queryFn: () => defensesApi.listSchedules('faculty'),
  });
  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'faculty'],
    queryFn: () => thesesApi.listAssignments('faculty'),
  });
  const { data: advisors = [] } = useQuery({
    queryKey: ['thesis-advisors'],
    queryFn: () => thesesApi.listAdvisors(),
  });

  // Panel form
  const [panelName, setPanelName] = useState('Hội đồng CNTT 02');
  const [panelLocation, setPanelLocation] = useState('B1-304');
  const [panelSessionAt, setPanelSessionAt] = useState('2026-06-21T08:00');
  const [chairId, setChairId] = useState('');
  const [secretaryId, setSecretaryId] = useState('');
  const [memberId, setMemberId] = useState('');

  const effChairId = chairId || advisors[0]?.user_id || '';
  const effSecretaryId = secretaryId || advisors[1]?.user_id || advisors[0]?.user_id || '';
  const effMemberId = memberId || advisors[2]?.user_id || advisors[0]?.user_id || '';

  // Schedule form
  const [panelId, setPanelId] = useState('');
  const [assignmentId, setAssignmentId] = useState('');
  const [room, setRoom] = useState('B1-302');
  const [startAt, setStartAt] = useState('2026-06-20T09:00');
  const [endAt, setEndAt] = useState('2026-06-20T10:00');

  const [rescheduleTarget, setRescheduleTarget] = useState<DefenseSchedule | null>(null);

  const effPanelId = panelId || panels[0]?.id || '';
  const effAssignmentId = assignmentId || assignments[0]?.id || '';

  const liveConflicts = useMemo(() => {
    const p = panels.find((x) => x.id === effPanelId);
    const a = assignments.find((x) => x.id === effAssignmentId);
    if (!p || !a || !startAt || !endAt) return [];
    const enrichedSchedules = schedules.map((s) => {
      const sp = panels.find((px) => px.id === s.panel_id);
      return {
        ...s,
        panel_staff_ids: sp?.members.map((m) => m.staff_id) ?? [],
      };
    });
    return findDefenseScheduleConflicts(
      {
        panel_id: p.id,
        assignment_id: a.id,
        student_id: a.student_id,
        advisor_id: a.advisor_id,
        room,
        start_at: new Date(startAt).toISOString(),
        end_at: new Date(endAt).toISOString(),
        panel_staff_ids: p.members.map((m) => m.staff_id),
      },
      enrichedSchedules,
    );
  }, [panels, assignments, schedules, effPanelId, effAssignmentId, room, startAt, endAt]);

  const createPanelMutation = useMutation({
    mutationFn: () =>
      defensesApi.createPanel({
        name: panelName,
        location: panelLocation,
        session_at: new Date(panelSessionAt).toISOString(),
        member_ids: [
          { staff_id: effChairId, role: 'CHAIR' },
          { staff_id: effSecretaryId, role: 'SECRETARY' },
          { staff_id: effMemberId, role: 'MEMBER' },
        ],
      }),
    onSuccess: () => {
      toast({ title: 'Đã thành lập Hội đồng bảo vệ mới', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['defense-panels'] });
    },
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
        description="Kiểm tra xung đột thời gian nửa mở [start, end) cho phòng, sinh viên, thành viên hội đồng và GVHD/GVPB."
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
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <FormField label="Chủ tịch HĐ">
                <Select value={chairId} onChange={(e) => setChairId(e.target.value)}>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.full_name}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField label="Thư ký">
                <Select value={secretaryId} onChange={(e) => setSecretaryId(e.target.value)}>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.full_name}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField label="Ủy viên">
                <Select value={memberId} onChange={(e) => setMemberId(e.target.value)}>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.full_name}
                    </option>
                  ))}
                </Select>
              </FormField>
            </div>
            <Button
              size="sm"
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
              <FormField label="Sinh viên & Đề tài">
                <Select value={effAssignmentId} onChange={(e) => setAssignmentId(e.target.value)}>
                  {assignments.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.student_name} ({a.student_code})
                    </option>
                  ))}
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
              disabled={liveConflicts.length > 0 || !effPanelId || !effAssignmentId}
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
              {s.status === 'SCHEDULED' && (
                <div className="flex flex-wrap gap-2">
                  <PanelBindingButton schedule={s} />
                  <Button variant="outline" size="sm" onClick={() => setRescheduleTarget(s)}>
                    Hoãn / Đổi lịch
                  </Button>
                </div>
              )}
            </div>
          ))}
        </CardContent>
      </Card>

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
