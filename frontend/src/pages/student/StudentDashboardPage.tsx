import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, BookOpen, Briefcase, CheckCircle2, FileWarning, Mail, Phone } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { notificationsApi } from '../../features/notifications/api';
import { thesesApi } from '../../features/theses/api';
import { formatDateTimeVN } from '../../lib/format';
import type {
  CompanyEvaluation,
  CourseEnrollment,
  CourseOffering,
  DefenseSchedule,
  FinalGrade,
  InternshipPlacement,
  InternshipSubmission,
  TopicProposal,
  ThesisAssignment,
  WeeklyReport,
} from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge, LateFlagBadge, UnverifiedBadge } from '../../components/common/StatusBadge';
import { Stepper, type StepItem } from '../../components/common/Stepper';
import { ParallelRoadmapCard } from '../../components/common/ParallelRoadmapCard';
import { DeadlineCountdown } from '../../components/common/DeadlineCountdown';
import { GradeBreakdown } from '../../components/forms/GradeBreakdown';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { Button } from '../../components/ui/button';

interface StudentDashboardPayload {
  offering: CourseOffering;
  enrollment: CourseEnrollment;
  internship: {
    placement: InternshipPlacement | null;
    submission: InternshipSubmission | null;
    company_evaluation: CompanyEvaluation | null;
    internship_grade: { id: string; score: number | null; status: string } | null;
  };
  thesis: {
    proposal: TopicProposal | null;
    assignment: ThesisAssignment | null;
    weekly_reports: WeeklyReport[];
    defense_schedule: DefenseSchedule | null;
  };
  grade: FinalGrade | null;
}

export function StudentDashboardPage() {
  const { me } = useAuth();

  const { data, isLoading } = useQuery({
    queryKey: ['dashboard', 'STUDENT', me?.user.id],
    queryFn: () => notificationsApi.getDashboard<StudentDashboardPayload>('STUDENT'),
  });

  const { data: advisors = [] } = useQuery({
    queryKey: ['thesis-advisors'],
    queryFn: () => thesesApi.listAdvisors(),
    enabled: Boolean(data?.thesis.assignment?.advisor_id),
  });

  const { data: myStaff } = useQuery({
    queryKey: ['thesis-my-staff', me?.user.id],
    queryFn: () => thesesApi.getMyStaff(),
    enabled: Boolean(data?.enrollment),
  });

  if (isLoading || !data) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-64 animate-pulse rounded-lg bg-slate-200 dark:bg-slate-800" />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="h-56 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
          <div className="h-56 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
        </div>
      </div>
    );
  }

  const { offering, enrollment, internship, thesis, grade } = data;
  if (!offering || !enrollment) {
    return (
      <div className="space-y-6">
        <PageHeader
          title={`Xin chào, ${me?.user.full_name}`}
          description="Bạn chưa được ghi danh vào đợt Thực tập & Đồ án tốt nghiệp đang hoạt động."
        />
        <Card>
          <CardContent className="p-6 text-sm text-slate-600 dark:text-slate-300">
            Vui lòng liên hệ Phòng Đào tạo hoặc Quản lý Khoa để hoàn tất ghi danh học phần.
          </CardContent>
        </Card>
      </div>
    );
  }
  const assignedAdvisor = myStaff?.assigned_advisor ?? advisors.find(
    (advisor) => advisor.user_id === thesis.assignment?.advisor_id,
  );
  const advisorDisplayName =
    myStaff?.assigned_advisor?.full_name ?? thesis.assignment?.advisor_name ?? 'Chưa phân công';

  const ttSteps: StepItem[] = [
    {
      key: 'placement',
      label: 'Đơn vị thực tập',
      description: internship.placement ? internship.placement.enterprise_name : 'Chưa có đơn vị',
      state: internship.placement ? 'done' : 'current',
    },
    {
      key: 'ongoing',
      label: 'Thực tập tại DN',
      description: internship.placement?.status === 'ACTIVE' ? 'Đang thực tập' : 'Chờ kích hoạt',
      state:
        internship.submission || internship.placement?.status === 'COMPLETED'
          ? 'done'
          : internship.placement
            ? 'current'
            : 'upcoming',
    },
    {
      key: 'final',
      label: 'Nộp hồ sơ cuối kỳ',
      description: internship.submission ? 'Đã nộp 1 bộ' : '1 bộ duy nhất',
      state: internship.submission
        ? 'done'
        : internship.placement
          ? 'current'
          : 'upcoming',
    },
    {
      key: 'graded',
      label: 'Xác minh & Chấm TT',
      description:
        internship.internship_grade?.score !== null && internship.internship_grade?.score !== undefined
          ? `${internship.internship_grade.score} đ`
          : 'Chờ xác minh',
      state:
        (internship.submission?.status === 'VERIFIED' || internship.submission?.status === 'GRADED') &&
        internship.internship_grade?.status === 'APPROVED'
          ? 'done'
          : internship.submission
            ? 'current'
            : 'upcoming',
    },
  ];

  const approvedWeeks = thesis.weekly_reports.filter((w) => w.status === 'APPROVED').length;
  const latestWeek = [...thesis.weekly_reports].sort((a, b) => b.week_no - a.week_no)[0];
  const latestVersion = latestWeek?.versions[latestWeek.versions.length - 1];
  const latestReview = latestVersion?.reviews[latestVersion.reviews.length - 1];

  const datnSteps: StepItem[] = [
    {
      key: 'topic',
      label: 'Đề xuất đề tài',
      description: thesis.assignment ? 'Khoa đã duyệt' : thesis.proposal ? 'Đang xét duyệt' : 'Chưa đề xuất',
      state: thesis.assignment ? 'done' : 'current',
    },
    {
      key: 'weekly',
      label: 'Báo cáo tuần ĐATN',
      description: `${approvedWeeks}/${thesis.weekly_reports.length} tuần đạt`,
      state:
        thesis.assignment?.defense_eligibility === 'READY' || thesis.defense_schedule
          ? 'done'
          : thesis.assignment
            ? 'current'
            : 'upcoming',
    },
    {
      key: 'final',
      label: 'Nộp quyển & Xét điều kiện',
      description: thesis.assignment?.defense_eligibility === 'READY' ? 'Đủ điều kiện' : 'Đang hoàn thiện',
      state: thesis.defense_schedule ? 'done' : thesis.assignment ? 'current' : 'upcoming',
    },
    {
      key: 'defense',
      label: 'Bảo vệ hội đồng',
      description: thesis.defense_schedule
        ? formatDateTimeVN(thesis.defense_schedule.start_at)
        : 'Chờ xếp lịch',
      state:
        thesis.defense_schedule?.status === 'COMPLETED'
          ? 'done'
          : thesis.defense_schedule
            ? 'current'
            : 'upcoming',
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Xin chào, ${me?.user.full_name}`}
        description={`${offering.name} · Mã SV: ${enrollment.student_code} · Lớp: ${enrollment.class_code} · Lần học thứ ${enrollment.attempt_no}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={enrollment.status} />
            {offering.thesis_submission_deadline && (
              <DeadlineCountdown
                targetIso={offering.thesis_submission_deadline}
                label="Hạn nộp ĐATN"
              />
            )}
          </div>
        }
      />

      {/* Next Action Banner */}
      <ParallelRoadmapCard
        internshipDeadline={offering.internship_submission_deadline}
        thesisDeadline={offering.thesis_submission_deadline}
        internshipApproved={internship.internship_grade?.status === 'APPROVED'}
        thesisVerified={thesis.assignment?.defense_eligibility === 'READY'}
        defenseReady={thesis.assignment?.defense_eligibility === 'READY'}
      />

      <Card className="bg-indigo-50/50 dark:bg-indigo-950/20 border-indigo-200/80 dark:border-indigo-900/60">
        <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
              Việc cần làm tiếp theo
            </p>
            <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
              {!internship.submission
                ? 'Hoàn thiện bộ hồ sơ Thực tập cuối kỳ (1 lần nộp duy nhất gồm báo cáo, minh chứng và phiếu đánh giá DN).'
                : latestWeek && latestWeek.status !== 'APPROVED'
                  ? `Cập nhật báo cáo Tuần ${latestWeek.week_no} Đồ án tốt nghiệp theo nhận xét của GVHD.`
                  : 'Theo dõi lịch bảo vệ và bảng điểm tổng hợp 12 tín chỉ.'}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Link to="/student/internship">
              <Button variant="outline" size="sm">
                Hồ sơ thực tập
              </Button>
            </Link>
            <Link to="/student/weekly-reports">
              <Button size="sm">
                Báo cáo tuần ĐATN
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>
        </CardContent>
      </Card>

      {/* 2 Independent Progress Cards */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-slate-100 dark:bg-slate-800 p-2 text-slate-700 dark:text-slate-200">
                <Briefcase className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-base font-semibold">1. Học phần Thực tập (4 tín chỉ · 40%)</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Chỉ nộp MỘT bộ hồ sơ cuối kỳ · Không yêu cầu báo cáo tuần
                </p>
              </div>
            </div>
            {internship.placement && <StatusBadge status={internship.placement.status} />}
          </CardHeader>
          <CardContent className="space-y-5">
            <Stepper steps={ttSteps} />

            <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-3.5 text-xs space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-slate-500 dark:text-slate-400">Đơn vị tiếp nhận:</span>
                <span className="font-semibold text-slate-900 dark:text-slate-100">
                  {internship.placement?.enterprise_name ?? 'Chưa có placement'}
                </span>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-slate-500 dark:text-slate-400">Hồ sơ cuối kỳ:</span>
                {internship.submission ? (
                  <StatusBadge status={internship.submission.status} />
                ) : (
                  <span className="text-amber-700 dark:text-amber-300 font-medium">Chưa nộp</span>
                )}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-slate-500 dark:text-slate-400">Phiếu đánh giá DN:</span>
                {internship.company_evaluation ? (
                  <div className="flex items-center gap-1.5">
                    <StatusBadge status={internship.company_evaluation.status} />
                    {internship.company_evaluation.uploaded_by_role === 'STUDENT' &&
                      internship.company_evaluation.status !== 'VERIFIED' && <UnverifiedBadge />}
                  </div>
                ) : (
                  <span className="text-slate-500">Chưa có phiếu</span>
                )}
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2">
              <Link to="/student/opportunities">
                <Button variant="outline" size="sm">
                  Tìm cơ hội thực tập
                </Button>
              </Link>
              <Link to="/student/internship">
                <Button size="sm">Quản lý hồ sơ cuối kỳ</Button>
              </Link>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-slate-100 dark:bg-slate-800 p-2 text-slate-700 dark:text-slate-200">
                <BookOpen className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-base font-semibold">2. Đồ án tốt nghiệp (8 tín chỉ · 60%)</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Đề tài cá nhân · Báo cáo tuần theo phiên bản bất biến
                </p>
              </div>
            </div>
            {thesis.assignment && <StatusBadge status={thesis.assignment.defense_eligibility} />}
          </CardHeader>
          <CardContent className="space-y-5">
            <Stepper steps={datnSteps} />

            <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-3.5 text-xs space-y-1.5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <span className="text-slate-500 dark:text-slate-400">Đề tài:</span>
                <span className="font-semibold text-slate-900 dark:text-slate-100 text-right max-w-xs">
                  {thesis.assignment?.topic_title ?? 'Chưa được phê duyệt đề tài'}
                </span>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-slate-500 dark:text-slate-400">Giảng viên hướng dẫn:</span>
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  {advisorDisplayName}
                </span>
              </div>
              {(thesis.assignment || myStaff?.assigned_advisor) && (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-slate-500 dark:text-slate-400">Email:</span>
                    {assignedAdvisor?.email ? (
                      <a
                        className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                        href={`mailto:${assignedAdvisor.email}`}
                      >
                        <Mail className="h-3 w-3" />
                        {assignedAdvisor.email}
                      </a>
                    ) : (
                      <span className="text-slate-500">Chưa cập nhật</span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-slate-500 dark:text-slate-400">Số điện thoại:</span>
                    {assignedAdvisor?.phone ? (
                      <a
                        className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                        href={`tel:${assignedAdvisor.phone}`}
                      >
                        <Phone className="h-3 w-3" />
                        {assignedAdvisor.phone}
                      </a>
                    ) : (
                      <span className="text-slate-500">Chưa cập nhật</span>
                    )}
                  </div>
                </>
              )}
              {latestWeek && (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-slate-500 dark:text-slate-400">
                    Tuần {latestWeek.week_no}:
                  </span>
                  <div className="flex items-center gap-1.5">
                    <StatusBadge status={latestWeek.status} />
                    {latestWeek.is_late && <LateFlagBadge />}
                  </div>
                </div>
              )}
            </div>

            {latestReview && (
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-semibold text-slate-800 dark:text-slate-200 inline-flex items-center gap-1.5">
                    {latestReview.decision === 'APPROVED' ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    ) : (
                      <FileWarning className="h-3.5 w-3.5 text-amber-600" />
                    )}
                    Nhận xét mới nhất của GVHD ({latestReview.reviewer_name})
                  </span>
                  <span className="text-slate-400 tabular-nums">
                    Phiên bản v{latestReview.revision_no}
                  </span>
                </div>
                <p className="text-slate-600 dark:text-slate-300 leading-relaxed">
                  {latestReview.comment}
                </p>
              </div>
            )}

            <div className="flex flex-wrap justify-end gap-2">
              <Link to="/student/thesis">
                <Button variant="outline" size="sm">
                  Chi tiết đề tài
                </Button>
              </Link>
              <Link to="/student/weekly-reports">
                <Button size="sm">Nộp báo cáo tuần</Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Grade Breakdown */}
      <GradeBreakdown grade={grade} />
    </div>
  );
}
