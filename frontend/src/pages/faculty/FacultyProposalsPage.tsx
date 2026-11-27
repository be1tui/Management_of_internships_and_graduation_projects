import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { thesesApi } from '../../features/theses/api';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { TopicProposal } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { FilePreview } from '../../components/files/FilePreview';
import { EmptyState } from '../../components/common/EmptyState';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';

export function FacultyProposalsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<TopicProposal | null>(null);
  const [approveTarget, setApproveTarget] = useState<TopicProposal | null>(null);
  const [rejectTarget, setRejectTarget] = useState<TopicProposal | null>(null);

  const { data: proposals = [] } = useQuery({
    queryKey: ['thesis-proposals', 'faculty'],
    queryFn: () => thesesApi.listProposals('faculty'),
  });

  const decideMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      reason,
    }: {
      id: string;
      decision: 'FACULTY_APPROVED' | 'REJECTED';
      reason?: string;
    }) => thesesApi.facultyApproveProposal(id, { decision, reason }),
    onSuccess: (updated) => {
      toast({
        title:
          updated.status === 'FACULTY_APPROVED'
            ? 'Đã phê duyệt chính thức đề tài (Cấp 2)'
            : 'Đã từ chối đề xuất đề tài',
        variant: 'success',
      });
      setSelected(updated);
      setApproveTarget(null);
      setRejectTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['thesis-proposals'] });
      void queryClient.invalidateQueries({ queryKey: ['thesis-assignments'] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Phê duyệt đề tài cấp Khoa (Cấp 2)"
        description="Khoa chỉ phê duyệt chính thức các đề xuất đã qua GVHD thẩm định (ADVISOR_APPROVED)."
      />

      {proposals.length === 0 ? (
        <EmptyState title="Không có đề xuất đề tài" />
      ) : (
        <div className="space-y-3">
          {proposals.map((p) => {
            const versions = p.versions ?? [];
            const latest = versions[versions.length - 1];
            return (
              <Card key={p.id}>
                <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold">{latest?.proposed_title}</h3>
                      <StatusBadge status={p.status} />
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-300">
                      SV: {p.student_name} ({p.student_code}) · GVHD: {p.advisor_name} ·{' '}
                      <span className="tabular-nums">{formatDateTimeVN(p.updated_at)}</span>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" onClick={() => setSelected(p)}>
                      Chi tiết
                    </Button>
                    {p.status === 'ADVISOR_APPROVED' && (
                      <>
                        <Button size="sm" onClick={() => setApproveTarget(p)}>
                          Phê duyệt chính thức
                        </Button>
                        <Button size="sm" variant="danger" onClick={() => setRejectTarget(p)}>
                          Từ chối
                        </Button>
                      </>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={
          selected?.versions?.length
            ? (selected.versions[selected.versions.length - 1]?.proposed_title ?? 'Chi tiết đề xuất')
            : 'Chi tiết đề xuất'
        }
        subtitle={selected ? `${selected.student_name} · GVHD: ${selected.advisor_name}` : ''}
      >
        {selected && (() => {
          const versions = selected.versions ?? [];
          const latest = versions[versions.length - 1];
          if (!latest) return null;
          return (
            <div className="space-y-4 text-xs">
              <StatusBadge status={selected.status} />
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 space-y-2 leading-relaxed">
                {latest.english_title && (
                  <p>
                    <strong>Tên tiếng Anh:</strong> {latest.english_title}
                  </p>
                )}
                {latest.problem_statement && (
                  <p>
                    <strong>Bài toán đặt ra:</strong> {latest.problem_statement}
                  </p>
                )}
                <p>
                  <strong>Mục tiêu:</strong> {latest.objectives}
                </p>
                <p>
                  <strong>Phạm vi:</strong> {latest.scope}
                </p>
                {latest.features && (
                  <p>
                    <strong>Chức năng chính:</strong> {latest.features}
                  </p>
                )}
                {latest.technology_stack && (
                  <p>
                    <strong>Công nghệ:</strong> {latest.technology_stack}
                  </p>
                )}
                {latest.keywords && (
                  <p>
                    <strong>Từ khóa:</strong> {latest.keywords}
                  </p>
                )}
                {latest.preliminary_plan && (
                  <p>
                    <strong>Kế hoạch sơ bộ:</strong> {latest.preliminary_plan}
                  </p>
                )}
              </div>
              <FilePreview fileId={latest.docx_file_id} fileName={latest.docx_file_name} />
            </div>
          );
        })()}
      </EntityDrawer>

      <ConfirmDialog
        open={Boolean(approveTarget)}
        onOpenChange={(o) => !o && setApproveTarget(null)}
        title="Phê duyệt chính thức đề tài ĐATN?"
        description="Hệ thống sẽ tạo/cập nhật ThesisAssignment ACTIVE và lịch báo cáo tuần cho sinh viên."
        confirmLabel="Phê duyệt cấp Khoa"
        loading={decideMutation.isPending}
        onConfirm={() => {
          if (approveTarget) {
            decideMutation.mutate({ id: approveTarget.id, decision: 'FACULTY_APPROVED' });
          }
        }}
      />

      <ApprovalModal
        open={Boolean(rejectTarget)}
        onOpenChange={(o) => !o && setRejectTarget(null)}
        title="Từ chối đề tài cấp Khoa"
        confirmLabel="Xác nhận từ chối"
        loading={decideMutation.isPending}
        onSubmit={(reason) => {
          if (rejectTarget) {
            decideMutation.mutate({ id: rejectTarget.id, decision: 'REJECTED', reason });
          }
        }}
      />
    </div>
  );
}
