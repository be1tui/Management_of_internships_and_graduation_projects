import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BookOpen, Briefcase, Building2, FileCheck2 } from 'lucide-react';
import { notificationsApi } from '../../features/notifications/api';
import type { WeeklyReport } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { ParallelRoadmapCard } from '../../components/common/ParallelRoadmapCard';
import { StatCard } from '../../components/common/StatCard';
import { LateFlagBadge, StatusBadge } from '../../components/common/StatusBadge';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { Button } from '../../components/ui/button';

interface FacultyDashboardPayload {
  queues: {
    external_requests: number;
    postings_moderation: number;
    proposals_approval: number;
    internship_verifications: number;
  };
  progress_by_class: Array<{
    class_code: string;
    has_placement: number;
    has_topic: number;
    ready_defense: number;
    total: number;
  }>;
  overdue_alerts: WeeklyReport[];
}

export function FacultyDashboardPage() {
  const { data } = useQuery({
    queryKey: ['dashboard', 'FACULTY'],
    queryFn: () => notificationsApi.getDashboard<FacultyDashboardPayload>('FACULTY'),
  });

  const queues = data?.queues;
  const chartData = data?.progress_by_class ?? [];
  const alerts = data?.overdue_alerts ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bảng điều hành Quản lý Khoa"
        description="Giám sát tiến độ Thực tập & Đồ án tốt nghiệp theo lớp, xử lý hồ sơ chờ duyệt và xếp lịch Hội đồng."
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/faculty/external-requests">
              <Button variant="outline">Duyệt DN tự tìm</Button>
            </Link>
            <Link to="/faculty/defenses">
              <Button>Xếp lịch Hội đồng</Button>
            </Link>
          </div>
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="DN tự tìm chờ duyệt"
          value={queues?.external_requests ?? 0}
          icon={<Building2 className="h-4 w-4" />}
          subtext="Cần xác minh giấy tiếp nhận"
        />
        <StatCard
          label="Tin tuyển chờ kiểm duyệt"
          value={queues?.postings_moderation ?? 0}
          icon={<Briefcase className="h-4 w-4" />}
          subtext="Doanh nghiệp liên kết gửi lên"
        />
        <StatCard
          label="Đề tài chờ Khoa duyệt (Cấp 2)"
          value={queues?.proposals_approval ?? 0}
          icon={<BookOpen className="h-4 w-4" />}
          subtext="Đã qua GVHD thẩm định"
        />
        <StatCard
          label="Hồ sơ TT chờ xác minh"
          value={queues?.internship_verifications ?? 0}
          icon={<FileCheck2 className="h-4 w-4" />}
          subtext="Đối chiếu phiếu đánh giá DN"
        />
      </div>

      <ParallelRoadmapCard />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <Card className="xl:col-span-2">
          <CardHeader>
            <h2 className="text-sm font-semibold">Tiến độ Thực tập & Đồ án theo lớp</h2>
          </CardHeader>
          <CardContent>
            <div className="h-72 w-full min-w-0">
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <BarChart data={chartData} margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="class_code" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar
                    dataKey="has_placement"
                    name="Đã có nơi TT"
                    fill="#4f46e5"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="has_topic"
                    name="Đã duyệt đề tài"
                    fill="#0ea5e9"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="ready_defense"
                    name="Đủ ĐK bảo vệ"
                    fill="#10b981"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card className="xl:col-span-1">
          <CardHeader>
            <h2 className="text-sm font-semibold">Cảnh báo báo cáo tuần ĐATN</h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {alerts.length === 0 ? (
              <p className="text-xs text-slate-500">Không có sinh viên trễ hạn báo cáo tuần.</p>
            ) : (
              alerts.map((w) => (
                <div
                  key={w.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold">
                      {w.student_name} ({w.student_code})
                    </span>
                    {w.is_late && <LateFlagBadge />}
                  </div>
                  <p className="text-slate-500">
                    Tuần {w.week_no} · {w.topic_title}
                  </p>
                  <StatusBadge status={w.status} />
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
