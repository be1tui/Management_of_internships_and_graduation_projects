import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import { Eye, X } from 'lucide-react';
import { internshipsApi } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { InternshipPosting } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';

const WORK_MODE_LABEL: Record<string, string> = {
  ONSITE: 'Tại văn phòng',
  HYBRID: 'Linh hoạt (Hybrid)',
  REMOTE: 'Từ xa',
};

export function FacultyPostingsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [detailTarget, setDetailTarget] = useState<InternshipPosting | null>(null);
  const [approveTarget, setApproveTarget] = useState<InternshipPosting | null>(null);
  const [rejectTarget, setRejectTarget] = useState<InternshipPosting | null>(null);

  const { data: res } = useQuery({
    queryKey: ['postings', 'faculty'],
    queryFn: () => internshipsApi.listPostings({ scope: 'faculty' }),
  });

  const moderateMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      reason,
    }: {
      id: string;
      decision: 'APPROVE' | 'REJECT';
      reason?: string;
    }) => internshipsApi.moderatePosting(id, { decision, reason }),
    onSuccess: () => {
      toast({ title: 'Đã cập nhật kiểm duyệt tin tuyển', variant: 'success' });
      setDetailTarget(null);
      setApproveTarget(null);
      setRejectTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['postings'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const postings = res?.data ?? [];

  const columns: DataColumn<InternshipPosting>[] = [
    {
      key: 'title',
      header: 'Tin tuyển dụng',
      render: (r) => (
        <div className="space-y-1">
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.title}</p>
          <p className="text-xs text-slate-500">
            {r.enterprise_name} · {r.location} · Trợ cấp: {r.allowance || 'Thỏa thuận'} · Chỉ tiêu:{' '}
            {r.quota}
          </p>
          {r.skills.length > 0 && (
            <div className="flex flex-wrap gap-1 pt-0.5">
              {r.skills.map((skill) => (
                <span
                  key={skill}
                  className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-600 dark:text-slate-300"
                >
                  {skill}
                </span>
              ))}
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'due_at',
      header: 'Hạn nhận hồ sơ',
      render: (r) => <span className="text-xs tabular-nums">{formatDateVN(r.due_at)}</span>,
    },
    {
      key: 'status',
      header: 'Trạng thái',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: 'Kiểm duyệt',
      align: 'right',
      render: (r) => (
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="outline" onClick={() => setDetailTarget(r)}>
            <Eye className="h-3.5 w-3.5" />
            Chi tiết
          </Button>
          {r.status === 'PENDING_REVIEW' && (
            <>
              <Button size="sm" onClick={() => setApproveTarget(r)}>
                Duyệt công bố
              </Button>
              <Button size="sm" variant="danger" onClick={() => setRejectTarget(r)}>
                Từ chối
              </Button>
            </>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Kiểm duyệt tin tuyển dụng thực tập"
        description="Tin chỉ hiển thị cho sinh viên sau khi Khoa duyệt công bố (PUBLISHED)."
      />

      <DataTable
        data={postings}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm tiêu đề tin hoặc doanh nghiệp..."
      />

      <Dialog.Root
        open={Boolean(detailTarget)}
        onOpenChange={(o) => !o && setDetailTarget(null)}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 max-h-[88vh] overflow-y-auto w-[92vw] max-w-xl -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-medium text-indigo-600 dark:text-indigo-400">
                  {detailTarget?.enterprise_name}
                </p>
                <Dialog.Title className="text-base font-semibold mt-0.5">
                  {detailTarget?.title}
                </Dialog.Title>
              </div>
              <div className="flex items-center gap-2">
                {detailTarget && <StatusBadge status={detailTarget.status} />}
                <Dialog.Close asChild>
                  <button type="button" className="rounded p-1 text-slate-400">
                    <X className="h-4 w-4" />
                  </button>
                </Dialog.Close>
              </div>
            </div>

            {detailTarget && (
              <div className="space-y-4 text-xs">
                <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 p-3.5">
                  <div>
                    <p className="text-slate-400">Vị trí tuyển</p>
                    <p className="font-medium mt-0.5">{detailTarget.position_name}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">Hình thức làm việc</p>
                    <p className="font-medium mt-0.5">
                      {WORK_MODE_LABEL[detailTarget.work_mode] ?? detailTarget.work_mode}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Địa điểm</p>
                    <p className="font-medium mt-0.5">{detailTarget.location || '—'}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">Tiền trợ cấp thực tập</p>
                    <p className="font-medium mt-0.5">
                      {detailTarget.allowance || 'Thỏa thuận / Không có'}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Chỉ tiêu</p>
                    <p className="font-medium mt-0.5 tabular-nums">
                      Còn {detailTarget.remaining_quota}/{detailTarget.quota} sinh viên
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Hạn nhận hồ sơ</p>
                    <p className="font-medium mt-0.5 tabular-nums">
                      {formatDateVN(detailTarget.due_at)}
                    </p>
                  </div>
                </div>

                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100 mb-1.5">
                    Kỹ năng yêu cầu
                  </p>
                  {detailTarget.skills.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {detailTarget.skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded-md bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-900 px-2 py-0.5 text-xs font-medium text-indigo-700 dark:text-indigo-300"
                        >
                          {skill}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="text-slate-400">Chưa khai báo kỹ năng</p>
                  )}
                </div>

                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100 mb-1">
                    Mô tả công việc
                  </p>
                  <p className="text-sm text-slate-600 dark:text-slate-300 whitespace-pre-line leading-relaxed">
                    {detailTarget.description || '—'}
                  </p>
                </div>

                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100 mb-1">
                    Yêu cầu ứng viên
                  </p>
                  <p className="text-sm text-slate-600 dark:text-slate-300 whitespace-pre-line leading-relaxed">
                    {detailTarget.requirements || '—'}
                  </p>
                </div>

                {detailTarget.moderation_note && (
                  <div className="rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50/60 dark:bg-amber-950/30 p-3">
                    <p className="font-semibold text-amber-800 dark:text-amber-300">
                      Ghi chú kiểm duyệt
                    </p>
                    <p className="mt-0.5 text-amber-700 dark:text-amber-200">
                      {detailTarget.moderation_note}
                    </p>
                  </div>
                )}

                {detailTarget.status === 'PENDING_REVIEW' && (
                  <div className="flex justify-end gap-2 border-t border-slate-200 dark:border-slate-800 pt-3">
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => setRejectTarget(detailTarget)}
                    >
                      Từ chối
                    </Button>
                    <Button size="sm" onClick={() => setApproveTarget(detailTarget)}>
                      Duyệt công bố
                    </Button>
                  </div>
                )}
              </div>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <ConfirmDialog
        open={Boolean(approveTarget)}
        onOpenChange={(o) => !o && setApproveTarget(null)}
        title="Duyệt công bố tin tuyển dụng?"
        description={`Tin "${approveTarget?.title}" của ${approveTarget?.enterprise_name} sẽ hiển thị ngay cho sinh viên ứng tuyển.`}
        confirmLabel="Công bố tin"
        loading={moderateMutation.isPending}
        onConfirm={() => {
          if (approveTarget) {
            moderateMutation.mutate({ id: approveTarget.id, decision: 'APPROVE' });
          }
        }}
      />

      <ApprovalModal
        open={Boolean(rejectTarget)}
        onOpenChange={(o) => !o && setRejectTarget(null)}
        title="Từ chối tin tuyển dụng"
        confirmLabel="Xác nhận từ chối"
        loading={moderateMutation.isPending}
        onSubmit={(reason) => {
          if (rejectTarget) {
            moderateMutation.mutate({ id: rejectTarget.id, decision: 'REJECT', reason });
          }
        }}
      />
    </div>
  );
}
