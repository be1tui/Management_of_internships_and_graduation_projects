import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { thesesApi } from '../../features/theses/api';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { TopicProposal } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { FilePreview } from '../../components/files/FilePreview';
import { EmptyState } from '../../components/common/EmptyState';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';

export function AdvisorProposalsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<TopicProposal | null>(null);
  const [confirmApprove, setConfirmApprove] = useState<TopicProposal | null>(null);
  const [modalDecision, setModalDecision] = useState<{
    proposal: TopicProposal;
    decision: 'CHANGES_REQUESTED' | 'REJECTED';
  } | null>(null);

  const { data: proposals = [] } = useQuery({
    queryKey: ['thesis-proposals', 'advisor'],
    queryFn: () => thesesApi.listProposals('advisor'),
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      reason,
    }: {
      id: string;
      decision: 'ADVISOR_APPROVED' | 'CHANGES_REQUESTED' | 'REJECTED';
      reason?: string;
    }) => thesesApi.advisorReviewProposal(id, { decision, reason }),
    onSuccess: (updated) => {
      toast({
        title: 'Đã cập nhật thẩm định đề xuất đề tài',
        description:
          updated.status === 'ADVISOR_APPROVED'
            ? 'Đề tài đã được chuyển lên Khoa phê duyệt cấp 2.'
            : undefined,
        variant: 'success',
      });
      setSelected(updated);
      setConfirmApprove(null);
      setModalDecision(null);
      void queryClient.invalidateQueries({ queryKey: ['thesis-proposals'] });
    },
    onError: (err: Error) => {
      toast({ title: 'Không thể cập nhật thẩm định', description: err.message, variant: 'error' });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Thẩm định đề xuất đề tài (Cấp 1)"
        description="GVHD kiểm tra đặc tả (.DOCX / .PDF), phạm vi và tính khả thi trước khi chuyển Khoa phê duyệt chính thức."
      />

      {proposals.length === 0 ? (
        <EmptyState title="Không có đề xuất đề tài nào" />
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
                      <h3 className="text-base font-semibold">
                        {latest?.proposed_title || 'Đề xuất đề tài'}
                      </h3>
                      <StatusBadge status={p.status} />
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-300">
                      Sinh viên: {p.student_name} ({p.student_code} · {p.class_code}) · Cập nhật:{' '}
                      <span className="tabular-nums">{formatDateTimeVN(p.updated_at)}</span>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" onClick={() => setSelected(p)}>
                      Xem đặc tả
                    </Button>
                    {p.status === 'SUBMITTED' && (
                      <Button size="sm" onClick={() => setConfirmApprove(p)}>
                        Đồng ý trình Khoa
                      </Button>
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
        subtitle={selected ? `${selected.student_name} (${selected.student_code})` : ''}
        footer={
          selected &&
          selected.status === 'SUBMITTED' && (
            <>
              <Button
                variant="danger"
                onClick={() => setModalDecision({ proposal: selected, decision: 'REJECTED' })}
              >
                Từ chối
              </Button>
              <Button
                variant="outline"
                onClick={() =>
                  setModalDecision({ proposal: selected, decision: 'CHANGES_REQUESTED' })
                }
              >
                Yêu cầu chỉnh sửa
              </Button>
              <Button onClick={() => setConfirmApprove(selected)}>
                Duyệt cấp 1 (Trình Khoa)
              </Button>
            </>
          )
        }
      >
        {selected && (() => {
          const versions = selected.versions ?? [];
          const latest = versions[versions.length - 1];
          if (!latest) return null;
          return (
            <div className="space-y-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Trạng thái</span>
                <StatusBadge status={selected.status} />
              </div>
              <div className="space-y-2 rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 leading-relaxed">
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
        open={Boolean(confirmApprove)}
        onOpenChange={(o) => !o && setConfirmApprove(null)}
        title="Duyệt cấp 1 và trình Khoa phê duyệt?"
        description="Sau khi GVHD duyệt, đề tài sẽ chuyển sang hàng đợi Khoa phê duyệt chính thức (Cấp 2)."
        confirmLabel="Duyệt trình Khoa"
        loading={reviewMutation.isPending}
        onConfirm={() => {
          if (confirmApprove) {
            reviewMutation.mutate({
              id: confirmApprove.id,
              decision: 'ADVISOR_APPROVED',
              reason: 'Đề cương rõ ràng, đồng ý trình Khoa phê duyệt.',
            });
          }
        }}
      />

      <ApprovalModal
        open={Boolean(modalDecision)}
        onOpenChange={(o) => !o && setModalDecision(null)}
        title={
          modalDecision?.decision === 'REJECTED'
            ? 'Từ chối đề xuất đề tài'
            : 'Yêu cầu sinh viên chỉnh sửa đề xuất'
        }
        confirmLabel="Gửi phản hồi"
        loading={reviewMutation.isPending}
        onSubmit={(reason) => {
          if (modalDecision) {
            reviewMutation.mutate({
              id: modalDecision.proposal.id,
              decision: modalDecision.decision,
              reason,
            });
          }
        }}
      />
    </div>
  );
}
