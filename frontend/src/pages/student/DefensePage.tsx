import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { CalendarDays, Gavel, MapPin, ShieldCheck } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { defensesApi } from '../../features/defenses/api';
import { formatDateTimeVN } from '../../lib/format';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EmptyState } from '../../components/common/EmptyState';
import { Card, CardContent, CardHeader } from '../../components/ui/card';

export function DefensePage() {
  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'student'],
    queryFn: () => thesesApi.listAssignments('student'),
  });
  const { data: schedules = [] } = useQuery({
    queryKey: ['defense-schedules', 'student'],
    queryFn: () => defensesApi.listSchedules('student'),
  });
  const { data: panels = [] } = useQuery({
    queryKey: ['defense-panels'],
    queryFn: () => defensesApi.listPanels(),
  });
  const { data: reviewerAssignments = [] } = useQuery({
    queryKey: ['reviewer-assignments', 'faculty'],
    queryFn: () => thesesApi.listReviewerAssignments('faculty'),
  });

  const activeAssignment = assignments[0] ?? null;
  const mySchedule =
    schedules.find((s) => s.assignment_id === activeAssignment?.id) ?? schedules[0] ?? null;
  const myPanel = mySchedule ? panels.find((p) => p.id === mySchedule.panel_id) : null;
  const myReview = reviewerAssignments.find((r) => r.assignment_id === activeAssignment?.id);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ & Lịch bảo vệ Đồ án tốt nghiệp"
        description="Theo dõi điều kiện bảo vệ, nhận xét phản biện độc lập, phòng thi và danh sách Hội đồng."
      />

      {!activeAssignment ? (
        <EmptyState title="Chưa có dữ liệu đề tài ĐATN" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <h2 className="text-sm font-semibold">Điều kiện bảo vệ & Phản biện</h2>
              </div>
              <StatusBadge status={activeAssignment.defense_eligibility} />
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <div>
                <p className="text-xs text-slate-500">Đề tài</p>
                <p className="font-semibold">{activeAssignment.topic_title}</p>
                {activeAssignment.eligibility_reason && (
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                    Ghi chú điều kiện: {activeAssignment.eligibility_reason}
                  </p>
                )}
              </div>

              <div className="border-t border-slate-100 dark:border-slate-800 pt-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Kết quả phản biện
                  </span>
                  {myReview?.evaluation ? (
                    <StatusBadge status={myReview.evaluation.conclusion} />
                  ) : (
                    <StatusBadge status="PENDING" />
                  )}
                </div>
                {myReview ? (
                  <div className="rounded-lg bg-slate-50 dark:bg-slate-950/60 p-3 text-xs space-y-1">
                    <p>
                      Giảng viên phản biện: <strong>{myReview.reviewer_name}</strong>
                    </p>
                    {myReview.evaluation && <p>{myReview.evaluation.comments}</p>}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">Chưa phân công giảng viên phản biện.</p>
                )}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <Gavel className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <h2 className="text-sm font-semibold">Lịch bảo vệ trước Hội đồng</h2>
              </div>
              {mySchedule ? (
                <StatusBadge status={mySchedule.status} />
              ) : (
                <StatusBadge status="PENDING" customLabel="Chưa xếp lịch" />
              )}
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              {!mySchedule ? (
                <p className="text-xs text-slate-500">
                  Khoa sẽ xếp lịch bảo vệ sau khi bạn đủ điều kiện và hoàn thành phản biện.
                </p>
              ) : (
                <>
                  <div className="rounded-lg border border-indigo-200 dark:border-indigo-900 bg-indigo-50/50 dark:bg-indigo-950/30 p-3.5 space-y-1.5 text-xs">
                    <p className="font-semibold text-sm text-slate-900 dark:text-slate-100">
                      {mySchedule.panel_name} (Lần bảo vệ #{mySchedule.attempt_no})
                    </p>
                    <p className="flex items-center gap-1.5 tabular-nums">
                      <CalendarDays className="h-3.5 w-3.5 text-indigo-600" />
                      {formatDateTimeVN(mySchedule.start_at)} – {formatDateTimeVN(mySchedule.end_at)}
                    </p>
                    <p className="flex items-center gap-1.5">
                      <MapPin className="h-3.5 w-3.5 text-indigo-600" />
                      Phòng: <strong>{mySchedule.room}</strong>
                    </p>
                  </div>

                  {myPanel && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                        Thành viên Hội đồng
                      </p>
                      <ul className="space-y-1.5 text-xs">
                        {myPanel.members.map((m) => (
                          <li
                            key={m.id}
                            className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2"
                          >
                            <span className="font-medium">{m.staff_name}</span>
                            <span className="text-slate-500">
                              {m.role === 'CHAIR'
                                ? 'Chủ tịch HĐ'
                                : m.role === 'SECRETARY'
                                  ? 'Thư ký'
                                  : 'Ủy viên'}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {mySchedule.minutes && (
                    <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1">
                      <p className="font-semibold">Biên bản Hội đồng: {mySchedule.minutes.conclusion}</p>
                      <p className="text-slate-600 dark:text-slate-300">{mySchedule.minutes.notes}</p>
                    </div>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
