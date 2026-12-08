import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, BookOpen, CalendarDays, ClipboardCheck, Users } from 'lucide-react';
import { notificationsApi } from '../../features/notifications/api';
import { thesesApi } from '../../features/theses/api';
import { useAuth } from '../../features/auth/auth-context';
import type { ThesisAssignment, WeeklyReport } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { ParallelRoadmapCard } from '../../components/common/ParallelRoadmapCard';
import { StatCard } from '../../components/common/StatCard';
import { LateFlagBadge, StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';

interface AdvisorDashboardPayload {
  stats: {
    supervised_students: number;
    pending_proposals: number;
    pending_weekly_reviews: number;
    late_reports: number;
    pending_final_reviews: number;
  };
  assignments: ThesisAssignment[];
  weekly_reports: WeeklyReport[];
}

export function AdvisorDashboardPage() {
  const { me } = useAuth();
  const { data } = useQuery({
    queryKey: ['dashboard', 'ADVISOR', me?.user.id],
    queryFn: () => notificationsApi.getDashboard<AdvisorDashboardPayload>('ADVISOR'),
  });

  const { data: advisorStudents = [] } = useQuery({
    queryKey: ['thesis-advisor-students'],
    queryFn: () => thesesApi.listAdvisorStudents(),
  });

  const stats = data?.stats;
  const assignments = data?.assignments ?? [];
  const reports = data?.weekly_reports ?? [];
  const supervisedCount = Math.max(stats?.supervised_students ?? 0, advisorStudents.length);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Cổng Giảng viên hướng dẫn · ${me?.user.full_name}`}
        description="Thẩm định đề tài (cấp 1), nhận xét báo cáo tuần ĐATN trên đúng phiên bản hiện hành và chấm điểm hướng dẫn."
        actions={
          <div className="flex gap-2">
            <Link to="/advisor/weekly-reports">
              <Button variant="outline">Nhận xét báo cáo tuần</Button>
            </Link>
            <Link to="/advisor/evaluations">
              <Button>Chấm điểm ĐATN</Button>
            </Link>
          </div>
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard
          label="SV đang hướng dẫn"
          value={supervisedCount}
          icon={<Users className="h-4 w-4" />}
        />
        <StatCard
          label="Đề xuất chờ duyệt"
          value={stats?.pending_proposals ?? 0}
          icon={<BookOpen className="h-4 w-4" />}
        />
        <StatCard
          label="Báo cáo tuần chờ nhận xét"
          value={stats?.pending_weekly_reviews ?? 0}
          icon={<CalendarDays className="h-4 w-4" />}
        />
        <StatCard
          label="Báo cáo trễ hạn"
          value={stats?.late_reports ?? 0}
          icon={<AlertTriangle className="h-4 w-4" />}
        />
        <StatCard
          label="Chờ chấm điểm ĐATN"
          value={stats?.pending_final_reviews ?? 0}
          icon={<ClipboardCheck className="h-4 w-4" />}
        />
      </div>

      <ParallelRoadmapCard />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Sinh viên hướng dẫn hiện tại</h2>
            <Link to="/advisor/students" className="text-xs text-indigo-600 dark:text-indigo-400 hover:underline">
              Xem tất cả
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {assignments.length > 0
              ? assignments.map((a) => (
                  <div
                    key={a.id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900 dark:text-slate-100">
                        {a.student_name} ({a.student_code})
                      </p>
                      <p className="truncate text-slate-500 mt-0.5">{a.topic_title}</p>
                    </div>
                    <StatusBadge status={a.defense_eligibility} />
                  </div>
                ))
              : advisorStudents.map((s) => (
                  <div
                    key={s.enrollment_id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900 dark:text-slate-100">
                        {s.student_name} ({s.student_code})
                      </p>
                      <p className="truncate text-slate-500 mt-0.5">
                        {s.topic_title ?? s.proposed_title ?? 'Sinh viên chưa gửi đề xuất đề tài'}
                      </p>
                    </div>
                    {s.proposal_status ? (
                      <StatusBadge status={s.proposal_status} />
                    ) : (
                      <span className="text-xs text-slate-400">Chưa đề xuất</span>
                    )}
                  </div>
                ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Hàng đợi báo cáo tuần gần đây</h2>
            <Link to="/advisor/weekly-reports" className="text-xs text-indigo-600 dark:text-indigo-400 hover:underline">
              Đi tới chấm tuần
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {reports.slice(0, 4).map((w) => (
              <div
                key={w.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs"
              >
                <div className="min-w-0">
                  <p className="font-semibold">
                    Tuần {w.week_no} · {w.student_name} ({w.student_code})
                  </p>
                  <p className="truncate text-slate-500 mt-0.5">{w.topic_title}</p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {w.is_late && <LateFlagBadge />}
                  <StatusBadge status={w.status} />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
