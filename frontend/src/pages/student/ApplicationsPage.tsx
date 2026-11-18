import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, X } from 'lucide-react';
import { internshipsApi } from '../../features/internships/api';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { InternshipApplication } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { DeadlineCountdown } from '../../components/common/DeadlineCountdown';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { Timeline } from '../../components/common/Timeline';
import { EmptyState } from '../../components/common/EmptyState';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';

export function ApplicationsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<InternshipApplication | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    app: InternshipApplication;
    decision: 'CONFIRM' | 'DECLINE';
  } | null>(null);

  const { data: apps = [] } = useQuery({
    queryKey: ['applications', 'student'],
    queryFn: () => internshipsApi.listApplications({ scope: 'student' }),
  });

  const confirmMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'CONFIRM' | 'DECLINE' }) =>
      internshipsApi.confirmOffer(id, decision),
    onSuccess: (_, vars) => {
      toast({
        title:
          vars.decision === 'CONFIRM'
            ? 'Đã xác nhận nhận thực tập'
            : 'Đã từ chối đề nghị giữ chỗ',
        description:
          vars.decision === 'CONFIRM'
            ? 'Các offer khác (nếu có) đã tự động đóng và Placement đang được kích hoạt.'
            : undefined,
        variant: 'success',
      });
      setConfirmAction(null);
      void queryClient.invalidateQueries({ queryKey: ['applications'] });
      void queryClient.invalidateQueries({ queryKey: ['placements'] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Đơn ứng tuyển & Đề nghị giữ chỗ (Offer 72h)"
        description="Khi nhận được đề nghị giữ chỗ (RESERVED), bạn có 72 giờ để xác nhận. Mỗi đợt chỉ có tối đa 1 placement ACTIVE."
      />

      {apps.length === 0 ? (
        <EmptyState
          title="Chưa có đơn ứng tuyển nào"
          description="Hãy vào mục Cơ hội thực tập để nộp CV tới doanh nghiệp liên kết."
        />
      ) : (
        <div className="space-y-3">
          {apps.map((app) => (
            <Card key={app.id}>
              <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1.5 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                      {app.posting_title}
                    </h3>
                    <StatusBadge status={app.status} />
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-300">
                    {app.enterprise_name} · CV: {app.cv_file_name} (v{app.cv_version}) · Nộp lúc{' '}
                    <span className="tabular-nums">{formatDateTimeVN(app.applied_at)}</span>
                  </p>
                  {app.status === 'RESERVED' && app.reserved_until && (
                    <div className="pt-1">
                      <DeadlineCountdown
                        targetIso={app.reserved_until}
                        label="Thời hạn giữ chỗ"
                      />
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  {app.status === 'RESERVED' && (
                    <>
                      <Button
                        size="sm"
                        onClick={() => setConfirmAction({ app, decision: 'CONFIRM' })}
                      >
                        <Check className="h-3.5 w-3.5" />
                        Xác nhận nhận thực tập
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setConfirmAction({ app, decision: 'DECLINE' })}
                      >
                        <X className="h-3.5 w-3.5" />
                        Từ chối offer
                      </Button>
                    </>
                  )}
                  <Button variant="ghost" size="sm" onClick={() => setSelected(app)}>
                    Lịch sử xử lý
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={selected?.posting_title ?? ''}
        subtitle={selected?.enterprise_name}
      >
        {selected && (
          <div className="space-y-5">
            <div className="flex items-center justify-between">
              <span className="text-xs text-slate-500">Trạng thái hiện tại</span>
              <StatusBadge status={selected.status} />
            </div>
            {selected.cover_letter && (
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
                <p className="font-semibold mb-1">Thư giới thiệu đã gửi</p>
                <p className="text-slate-600 dark:text-slate-300">{selected.cover_letter}</p>
              </div>
            )}
            <Timeline
              items={(selected.timeline ?? []).map((ev) => ({
                id: ev.id,
                title: ev.note,
                status: ev.status,
                actor: ev.actor_name,
                timestamp: ev.created_at,
              }))}
            />
          </div>
        )}
      </EntityDrawer>

      <ConfirmDialog
        open={Boolean(confirmAction)}
        onOpenChange={(o) => !o && setConfirmAction(null)}
        title={
          confirmAction?.decision === 'CONFIRM'
            ? 'Xác nhận nhận thực tập tại doanh nghiệp này?'
            : 'Từ chối đề nghị giữ chỗ?'
        }
        description={
          confirmAction?.decision === 'CONFIRM'
            ? `Sau khi xác nhận thực tập tại ${confirmAction.app.enterprise_name}, các đơn ứng tuyển đang giữ chỗ khác (nếu có) sẽ bị hủy tự động theo quy tắc 1 placement ACTIVE.`
            : `Bạn chắc chắn muốn từ chối đề nghị thực tập tại ${confirmAction?.app.enterprise_name}?`
        }
        variant={confirmAction?.decision === 'DECLINE' ? 'danger' : 'primary'}
        confirmLabel={confirmAction?.decision === 'CONFIRM' ? 'Xác nhận nhận' : 'Từ chối'}
        loading={confirmMutation.isPending}
        onConfirm={() => {
          if (confirmAction) {
            confirmMutation.mutate({
              id: confirmAction.app.id,
              decision: confirmAction.decision,
            });
          }
        }}
      />
    </div>
  );
}
