import React, { useEffect, useRef, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, BookOpen, CheckCircle2, Info, Mail, Phone, UserCheck } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { thesesApi } from '../../features/theses/api';
import { DraftPanel } from '../../features/similarity/DraftPanel';
import { SimilarityButton } from '../../features/similarity/ReportPanel';
import { useSimilarityScope } from '../../features/similarity/state';
import { topicProposalSchema, type TopicProposalValues } from '../../lib/validators';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Stepper, type StepItem } from '../../components/common/Stepper';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { FilePreview } from '../../components/files/FilePreview';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Textarea } from '../../components/ui/input';

export function ThesisPage() {
  const { toast } = useToast();
  const { me } = useAuth();
  const queryClient = useQueryClient();
  const similarityScope = useSimilarityScope();

  const [docxFiles, setDocxFiles] = useState<UploadedFileItem[]>([]);
  const [finalReportFiles, setFinalReportFiles] = useState<UploadedFileItem[]>([]);
  const [slideFiles, setSlideFiles] = useState<UploadedFileItem[]>([]);
  const [githubUrl, setGithubUrl] = useState('');
  const [commitSha, setCommitSha] = useState('');
  const [productUrl, setProductUrl] = useState('');
  const prefilledRevisionRef = useRef<string | null>(null);
  const proposalFormRef = useRef<HTMLDivElement | null>(null);

  const { data: proposals = [] } = useQuery({
    queryKey: ['thesis-proposals', 'student'],
    queryFn: () => thesesApi.listProposals('student'),
  });

  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'student'],
    queryFn: () => thesesApi.listAssignments('student'),
  });

  const { data: advisors = [] } = useQuery({
    queryKey: ['thesis-advisors'],
    queryFn: () => thesesApi.listAdvisors(),
  });

  const { data: myStaff } = useQuery({
    queryKey: ['thesis-my-staff', me?.user.id],
    queryFn: () => thesesApi.getMyStaff(),
  });

  const { data: topics = [] } = useQuery({
    queryKey: ['thesis-topics'],
    queryFn: () => thesesApi.listTopics(),
  });

  const activeAssignment = assignments[0] ?? null;
  const activeProposal = proposals[0] ?? null;
  const assignedAdvisor =
    myStaff?.assigned_advisor ??
    advisors.find((advisor) => advisor.user_id === activeAssignment?.advisor_id);

  const { data: finalSubmission } = useQuery({
    queryKey: ['thesis-submission', activeAssignment?.id],
    queryFn: () => thesesApi.getThesisSubmission(activeAssignment!.id),
    enabled: Boolean(activeAssignment),
  });

  const {
    register,
    handleSubmit,
    setValue,
    reset,
    formState: { errors },
  } = useForm<TopicProposalValues>({
    resolver: zodResolver(topicProposalSchema),
    defaultValues: {
      advisor_id: '',
      proposed_title: '',
      english_title: '',
      problem_statement: '',
      objectives: '',
      scope: '',
      features: '',
      technology_stack: '',
      preliminary_plan: '',
      keywords: '',
    },
  });

  const isEditingRevision = activeProposal?.status === 'CHANGES_REQUESTED';
  const latestProposalVersion = activeProposal?.versions?.length
    ? activeProposal.versions[activeProposal.versions.length - 1]
    : null;

  useEffect(() => {
    if (!isEditingRevision || !activeProposal || !latestProposalVersion) {
      prefilledRevisionRef.current = null;
      return;
    }
    const key = `${activeProposal.id}:${latestProposalVersion.id}`;
    if (prefilledRevisionRef.current === key) return;
    prefilledRevisionRef.current = key;
    reset({
      advisor_id: activeProposal.advisor_id ?? '',
      proposed_title: latestProposalVersion.proposed_title ?? '',
      english_title: latestProposalVersion.english_title ?? '',
      problem_statement: latestProposalVersion.problem_statement ?? '',
      objectives: latestProposalVersion.objectives ?? '',
      scope: latestProposalVersion.scope ?? '',
      features: latestProposalVersion.features ?? '',
      technology_stack: latestProposalVersion.technology_stack ?? '',
      preliminary_plan: latestProposalVersion.preliminary_plan ?? '',
      keywords: latestProposalVersion.keywords ?? '',
    });
    if (latestProposalVersion.docx_file_id) {
      setDocxFiles([
        {
          file_id: latestProposalVersion.docx_file_id,
          name: latestProposalVersion.docx_file_name || 'de-cuong-hien-tai.docx',
          size_bytes: 0,
          mime_type: 'application/octet-stream',
        },
      ]);
    }
  }, [isEditingRevision, activeProposal, latestProposalVersion, reset]);

  const proposeMutation = useMutation({
    mutationFn: (vals: TopicProposalValues) => {
      if (!myStaff?.assigned_advisor?.user_id) {
        throw new Error('Khoa chưa phân công Giảng viên hướng dẫn cho bạn.');
      }
      if (!docxFiles[0]?.file_id) {
        throw new Error('Vui lòng tải lên tệp thuyết minh đề cương (DOCX/PDF) trước khi nộp.');
      }
      return thesesApi.createProposal({
        advisor_id: myStaff.assigned_advisor.user_id,
        proposed_title: vals.proposed_title,
        english_title: vals.english_title || undefined,
        problem_statement: vals.problem_statement,
        objectives: vals.objectives,
        scope: vals.scope,
        features: vals.features,
        technology_stack: vals.technology_stack,
        keywords: vals.keywords,
        preliminary_plan: vals.preliminary_plan,
        docx_file_id: docxFiles[0].file_id,
        submit_now: true,
        proposal_id: isEditingRevision ? activeProposal?.id : undefined,
      });
    },
    onSuccess: () => {
      toast({
        title: isEditingRevision
          ? 'Đã nộp lại bản chỉnh sửa đề xuất đề tài'
          : 'Đã nộp đề xuất đề tài (2 cấp xét duyệt)',
        description: 'Đề xuất đã được gửi tới GVHD thẩm định trước khi trình Khoa phê duyệt.',
        variant: 'success',
      });
      setDocxFiles([]);
      reset();
      void queryClient.invalidateQueries({ queryKey: ['thesis-proposals'] });
    },
    onError: (err: Error) => {
      toast({ title: 'Không thể nộp đề xuất', description: err.message, variant: 'error' });
    },
  });

  const submitFinalMutation = useMutation({
    mutationFn: () => {
      if (!finalReportFiles[0]?.file_id) {
        throw new Error('Vui lòng tải lên quyển báo cáo ĐATN (PDF/DOCX) trước khi nộp.');
      }
      return thesesApi.submitThesisFinal(activeAssignment!.id, {
        report_file_id: finalReportFiles[0].file_id,
        slide_file_id: slideFiles[0]?.file_id,
        github_url: githubUrl || undefined,
        commit_sha: commitSha || undefined,
        product_url: productUrl || undefined,
      });
    },
    onSuccess: () => {
      toast({ title: 'Đã nộp hồ sơ Đồ án cuối kỳ', variant: 'success' });
      setFinalReportFiles([]);
      setSlideFiles([]);
      void queryClient.invalidateQueries({ queryKey: ['thesis-submission'] });
      void queryClient.invalidateQueries({ queryKey: similarityScope });
    },
    onError: (err: Error) => {
      toast({ title: 'Không thể nộp hồ sơ cuối kỳ', description: err.message, variant: 'error' });
    },
  });

  const proposalStatus = activeProposal?.status;
  const proposalSteps: StepItem[] = [
    {
      key: 'submit',
      label: 'Sinh viên nộp đề xuất + DOCX',
      state: activeProposal ? 'done' : 'current',
    },
    {
      key: 'advisor',
      label: 'GVHD thẩm định (Cấp 1)',
      state:
        proposalStatus === 'ADVISOR_APPROVED' ||
        proposalStatus === 'FACULTY_APPROVED' ||
        proposalStatus === 'APPROVED'
          ? 'done'
          : proposalStatus === 'REJECTED' || proposalStatus === 'CHANGES_REQUESTED'
            ? 'error'
            : activeProposal
              ? 'current'
              : 'upcoming',
    },
    {
      key: 'faculty',
      label: 'Khoa phê duyệt chính thức (Cấp 2)',
      state:
        proposalStatus === 'FACULTY_APPROVED' || proposalStatus === 'APPROVED'
          ? 'done'
          : proposalStatus === 'ADVISOR_APPROVED'
            ? 'current'
            : 'upcoming',
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Đề tài Đồ án tốt nghiệp (8 tín chỉ)"
        description="Mỗi sinh viên thực hiện 1 đề tài cá nhân độc lập; quy trình phê duyệt gồm 2 cấp (GVHD → Khoa)."
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs text-slate-600 dark:text-slate-300">
        <Info className="h-4 w-4 text-indigo-600 dark:text-indigo-400 mt-0.5 shrink-0" />
        <span>
          Hệ thống áp dụng mô hình đề tài cá nhân (1 sinh viên / 1 đề tài) và yêu cầu đặc tả chi tiết định dạng <strong>.DOCX</strong> khi nộp đề xuất mới hoặc sửa đổi đề tài.
        </span>
      </div>

      {/* Khoa-assigned Advisor & Reviewer Card (always visible at top before proposal approval) */}
      {!activeAssignment && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-base font-semibold">Giảng viên được Khoa phân công</h2>
            </div>
            {myStaff?.offering_name && (
              <span className="text-xs text-slate-500">{myStaff.offering_name}</span>
            )}
          </CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 space-y-1.5">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Giảng viên hướng dẫn (GVHD)
              </p>
              {myStaff?.assigned_advisor ? (
                <>
                  <p className="font-semibold text-slate-900 dark:text-slate-100">
                    {myStaff.assigned_advisor.title ? `${myStaff.assigned_advisor.title} ` : ''}
                    {myStaff.assigned_advisor.full_name}
                  </p>
                  {myStaff.assigned_advisor.expertise && (
                    <p className="text-xs text-slate-500">{myStaff.assigned_advisor.expertise}</p>
                  )}
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600 dark:text-slate-300 pt-1">
                    {myStaff.assigned_advisor.email && (
                      <a
                        className="inline-flex items-center gap-1 text-indigo-600 hover:underline dark:text-indigo-400"
                        href={`mailto:${myStaff.assigned_advisor.email}`}
                      >
                        <Mail className="h-3.5 w-3.5" />
                        {myStaff.assigned_advisor.email}
                      </a>
                    )}
                    {myStaff.assigned_advisor.phone && (
                      <a
                        className="inline-flex items-center gap-1 text-indigo-600 hover:underline dark:text-indigo-400"
                        href={`tel:${myStaff.assigned_advisor.phone}`}
                      >
                        <Phone className="h-3.5 w-3.5" />
                        {myStaff.assigned_advisor.phone}
                      </a>
                    )}
                  </div>
                </>
              ) : (
                <p className="text-xs font-medium text-amber-600 dark:text-amber-400">
                  Khoa chưa phân công Giảng viên hướng dẫn cho bạn.
                </p>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 space-y-1.5">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Giảng viên phản biện độc lập (GVPB)
              </p>
              {myStaff?.assigned_reviewer ? (
                <>
                  <p className="font-semibold text-slate-900 dark:text-slate-100">
                    {myStaff.assigned_reviewer.title ? `${myStaff.assigned_reviewer.title} ` : ''}
                    {myStaff.assigned_reviewer.full_name}
                  </p>
                  {myStaff.assigned_reviewer.expertise && (
                    <p className="text-xs text-slate-500">{myStaff.assigned_reviewer.expertise}</p>
                  )}
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600 dark:text-slate-300 pt-1">
                    {myStaff.assigned_reviewer.email && (
                      <a
                        className="inline-flex items-center gap-1 text-indigo-600 hover:underline dark:text-indigo-400"
                        href={`mailto:${myStaff.assigned_reviewer.email}`}
                      >
                        <Mail className="h-3.5 w-3.5" />
                        {myStaff.assigned_reviewer.email}
                      </a>
                    )}
                    {myStaff.assigned_reviewer.phone && (
                      <a
                        className="inline-flex items-center gap-1 text-indigo-600 hover:underline dark:text-indigo-400"
                        href={`tel:${myStaff.assigned_reviewer.phone}`}
                      >
                        <Phone className="h-3.5 w-3.5" />
                        {myStaff.assigned_reviewer.phone}
                      </a>
                    )}
                  </div>
                </>
              ) : (
                <p className="text-xs text-slate-400">Khoa chưa phân công Giảng viên phản biện.</p>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Active Assignment */}
      {activeAssignment && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-base font-semibold">Đề tài chính thức đang thực hiện</h2>
            </div>
            <StatusBadge status={activeAssignment.status} />
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                {activeAssignment.topic_title}
              </h3>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                Giảng viên hướng dẫn: <strong>{activeAssignment.advisor_name}</strong> · Điều kiện bảo vệ:{' '}
                <StatusBadge status={activeAssignment.defense_eligibility} />
              </p>
              <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-600 dark:text-slate-300">
                <span className="inline-flex items-center gap-1.5">
                  <Mail className="h-4 w-4 text-slate-400" />
                  {assignedAdvisor?.email ? (
                    <a
                      className="text-indigo-600 hover:underline dark:text-indigo-400"
                      href={`mailto:${assignedAdvisor.email}`}
                    >
                      {assignedAdvisor.email}
                    </a>
                  ) : (
                    'Email chưa cập nhật'
                  )}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Phone className="h-4 w-4 text-slate-400" />
                  {assignedAdvisor?.phone ? (
                    <a
                      className="text-indigo-600 hover:underline dark:text-indigo-400"
                      href={`tel:${assignedAdvisor.phone}`}
                    >
                      {assignedAdvisor.phone}
                    </a>
                  ) : (
                    'Số điện thoại chưa cập nhật'
                  )}
                </span>
              </div>
              {activeAssignment.eligibility_reason && (
                <p className="mt-1 text-xs text-slate-500">{activeAssignment.eligibility_reason}</p>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Proposal 2-tier Status */}
      {activeProposal && (
        <Card>
          <CardHeader>
            <div>
              <h2 className="text-sm font-semibold">Tiến trình xét duyệt đề xuất đề tài</h2>
              <p className="text-xs text-slate-500">
                Cập nhật: {formatDateTimeVN(activeProposal.updated_at)}
              </p>
            </div>
            <StatusBadge status={activeProposal.status} />
          </CardHeader>
          <CardContent className="space-y-4">
            <Stepper steps={proposalSteps} />
            {(activeProposal.status === 'CHANGES_REQUESTED' || activeProposal.status === 'REJECTED') &&
              activeProposal.advisor_feedback && (
                <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50/80 dark:bg-amber-950/30 p-3.5 text-xs space-y-2">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-2 text-amber-800 dark:text-amber-300">
                      <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
                      <div>
                        <p className="font-semibold">
                          {activeProposal.status === 'CHANGES_REQUESTED'
                            ? 'GVHD yêu cầu chỉnh sửa đề xuất:'
                            : 'Lý do từ chối từ GVHD:'}
                        </p>
                        <p className="mt-0.5 text-slate-700 dark:text-slate-200">
                          {activeProposal.advisor_feedback}
                        </p>
                      </div>
                    </div>
                    {activeProposal.status === 'CHANGES_REQUESTED' && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          proposalFormRef.current?.scrollIntoView({ behavior: 'smooth' })
                        }
                      >
                        Chỉnh sửa & nộp lại
                      </Button>
                    )}
                  </div>
                </div>
              )}
            {Boolean(activeProposal.versions?.length) && (
              <div className="space-y-2 pt-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Lịch sử phiên bản đề xuất ({activeProposal.versions.length})
                </p>
                {activeProposal.versions.map((ver) => (
                  <div
                    key={ver.id}
                    className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-2 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">
                        Phiên bản v{ver.revision_no}: {ver.proposed_title}
                      </span>
                      <span className="text-slate-400 tabular-nums">
                        {formatDateTimeVN(ver.submitted_at || ver.created_at)}
                      </span>
                    </div>
                    <p className="text-slate-600 dark:text-slate-300">
                      Công nghệ: {ver.technology_stack} · Từ khóa: {ver.keywords}
                    </p>
                    <FilePreview fileId={ver.docx_file_id} fileName={ver.docx_file_name} />
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Final Thesis Submission when assigned */}
      {activeAssignment && (
        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Nộp quyển Đồ án & Sản phẩm cuối kỳ</h2>
            {finalSubmission && <StatusBadge status={finalSubmission.status} />}
          </CardHeader>
          <CardContent className="space-y-4">
            {finalSubmission && finalSubmission.versions.length > 0 && (
              <div className="space-y-2">
                {finalSubmission.versions.map((v) => (
                  <div
                    key={v.id}
                    className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-2 text-xs"
                  >
                    <div className="flex justify-between">
                      <span className="font-semibold">Phiên bản quyển cuối kỳ v{v.revision_no}</span>
                      <span className="text-slate-400 tabular-nums">
                        {formatDateTimeVN(v.submitted_at)}
                      </span>
                    </div>
                    <FilePreview fileId={v.report_file_id} fileName={v.report_file_name} />
                    <SimilarityButton versionId={v.id} title={`Phiên bản v${v.revision_no}`} action="STUDENT_EXPLANATION" />
                    {v.slide_file_name && <FilePreview fileId={v.slide_file_id ?? undefined} fileName={v.slide_file_name} />}
                    {v.github_url && (
                      <p className="text-slate-600 dark:text-slate-300">
                        GitHub: <span className="font-mono">{v.github_url}</span>
                        {v.commit_sha ? ` (commit ${v.commit_sha})` : ''}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}

            <DraftPanel key={activeAssignment.id} assignmentId={activeAssignment.id} />

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
              <FileUploadDropzone
                category="REPORT"
                label="Quyển báo cáo ĐATN (PDF/DOCX)"
                files={finalReportFiles}
                onChange={setFinalReportFiles}
              />
              <FileUploadDropzone
                category="REPORT"
                label="Slide bảo vệ (PDF)"
                files={slideFiles}
                onChange={setSlideFiles}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <FormField label="GitHub Repository URL">
                <Input
                  placeholder="https://github.com/..."
                  value={githubUrl}
                  onChange={(e) => setGithubUrl(e.target.value)}
                />
              </FormField>
              <FormField label="Commit SHA chốt bảo vệ">
                <Input
                  placeholder="a1b2c3d"
                  value={commitSha}
                  onChange={(e) => setCommitSha(e.target.value)}
                />
              </FormField>
              <FormField label="Demo / Product URL">
                <Input
                  placeholder="https://demo.app"
                  value={productUrl}
                  onChange={(e) => setProductUrl(e.target.value)}
                />
              </FormField>
            </div>

            <div className="flex justify-end">
              <Button
                disabled={finalReportFiles.length === 0}
                loading={submitFinalMutation.isPending}
                onClick={() => submitFinalMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                Nộp hồ sơ ĐATN cuối kỳ
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Proposal submission / topic suggestions */}
      {!activeAssignment &&
        (!activeProposal ||
          activeProposal.status === 'CHANGES_REQUESTED' ||
          activeProposal.status === 'REJECTED') && (
        <div ref={proposalFormRef} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card className="lg:col-span-2">
            <CardHeader>
              <h2 className="text-sm font-semibold">
                {isEditingRevision
                  ? `Chỉnh sửa đề xuất & Nộp lại phiên bản v${(latestProposalVersion?.revision_no ?? 1) + 1}`
                  : 'Đề xuất đề tài mới (Kèm file đặc tả .DOCX / .PDF)'}
              </h2>
            </CardHeader>
            <CardContent>
              {isEditingRevision && activeProposal?.advisor_feedback && (
                <div className="mb-4 rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/30 p-3 text-xs text-amber-800 dark:text-amber-300">
                  <strong>Góp ý cần sửa từ GVHD:</strong> {activeProposal.advisor_feedback}
                </div>
              )}
              <form
                onSubmit={handleSubmit((vals) => {
                  if (docxFiles.length === 0) {
                    toast({
                      title: 'Thiếu file đặc tả đề tài (.DOCX hoặc .PDF)',
                      variant: 'warning',
                    });
                    return;
                  }
                  proposeMutation.mutate(vals);
                })}
                className="space-y-4"
              >
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3.5 text-sm space-y-1">
                  <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                    Giảng viên hướng dẫn (Khoa phân công)
                  </p>
                  {myStaff?.assigned_advisor ? (
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900 dark:text-slate-100">
                        {myStaff.assigned_advisor.title ? `${myStaff.assigned_advisor.title} ` : ''}
                        {myStaff.assigned_advisor.full_name}
                      </span>
                      {myStaff.assigned_advisor.email && (
                        <span className="text-xs text-slate-500">{myStaff.assigned_advisor.email}</span>
                      )}
                    </div>
                  ) : (
                    <p className="text-xs font-medium text-amber-600 dark:text-amber-400">
                      Khoa chưa phân công Giảng viên hướng dẫn cho bạn. Vui lòng chờ Khoa phân công trước khi nộp đề xuất đề tài.
                    </p>
                  )}
                  {myStaff?.assigned_reviewer && (
                    <p className="text-xs text-slate-500 pt-1">
                      Giảng viên phản biện (Khoa phân công):{' '}
                      <strong className="text-slate-700 dark:text-slate-200">
                        {myStaff.assigned_reviewer.title ? `${myStaff.assigned_reviewer.title} ` : ''}
                        {myStaff.assigned_reviewer.full_name}
                      </strong>
                    </p>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <FormField label="Tên đề tài tiếng Việt" error={errors.proposed_title?.message} required>
                    <Input placeholder="Xây dựng hệ thống..." {...register('proposed_title')} />
                  </FormField>
                  <FormField label="Tên tiếng Anh (tùy chọn)">
                    <Input placeholder="Building a..." {...register('english_title')} />
                  </FormField>
                </div>

                <FormField label="Bài toán đặt ra" error={errors.problem_statement?.message} required>
                  <Textarea rows={2} {...register('problem_statement')} />
                </FormField>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <FormField label="Mục tiêu đề tài" error={errors.objectives?.message} required>
                    <Textarea rows={2} {...register('objectives')} />
                  </FormField>
                  <FormField label="Phạm vi thực hiện" error={errors.scope?.message} required>
                    <Textarea rows={2} {...register('scope')} />
                  </FormField>
                </div>
                <FormField label="Chức năng chính dự kiến" error={errors.features?.message} required>
                  <Textarea rows={2} {...register('features')} />
                </FormField>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <FormField label="Công nghệ sử dụng" error={errors.technology_stack?.message} required>
                    <Input placeholder="React, FastAPI, PostgreSQL..." {...register('technology_stack')} />
                  </FormField>
                  <FormField label="Từ khóa" error={errors.keywords?.message} required>
                    <Input placeholder="RBAC, Workflow, FastAPI" {...register('keywords')} />
                  </FormField>
                </div>
                <FormField label="Kế hoạch triển khai sơ bộ" error={errors.preliminary_plan?.message} required>
                  <Textarea rows={2} {...register('preliminary_plan')} />
                </FormField>

                <FileUploadDropzone
                  category="TOPIC_DOCX"
                  label="Tệp đề cương chi tiết (.DOCX / .PDF)"
                  files={docxFiles}
                  onChange={setDocxFiles}
                />

                <div className="flex justify-end">
                  <Button type="submit" loading={proposeMutation.isPending}>
                    {isEditingRevision
                      ? `Nộp lại phiên bản v${(latestProposalVersion?.revision_no ?? 1) + 1} cho GVHD`
                      : 'Nộp đề xuất cho GVHD'}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          <Card className="lg:col-span-1">
            <CardHeader>
              <h2 className="text-sm font-semibold">Kho đề tài gợi ý từ Giảng viên</h2>
            </CardHeader>
            <CardContent className="space-y-3">
              {topics.map((t) => (
                <div
                  key={t.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-1.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold text-slate-900 dark:text-slate-100">{t.title}</p>
                    <StatusBadge status={t.status} />
                  </div>
                  <p className="text-slate-500">Đề xuất bởi: {t.creator_name}</p>
                  <p className="text-slate-600 dark:text-slate-300">{t.description}</p>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setValue('proposed_title', t.title);
                      setValue('scope', t.scope || '');
                      setValue('technology_stack', t.technology_stack || '');
                      setValue('keywords', t.keywords || '');
                      toast({ title: 'Đã điền mẫu đề tài vào biểu mẫu', variant: 'info' });
                    }}
                  >
                    Chọn làm mẫu đề xuất
                  </Button>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
