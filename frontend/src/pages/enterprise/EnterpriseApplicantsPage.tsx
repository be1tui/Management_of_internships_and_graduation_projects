import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { internshipsApi } from '../../features/internships/api';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { ApplicationStatus, InternshipApplication } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { FilePreview } from '../../components/files/FilePreview';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';

export function EnterpriseApplicantsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<InternshipApplication | null>(null);
  const [rejectTarget, setRejectTarget] = useState<InternshipApplication | null>(null);
  const [offerTarget, setOfferTarget] = useState<InternshipApplication | null>(null);

  const { data: apps = [] } = useQuery({
    queryKey: ['applications', 'enterprise'],
    queryFn: () => internshipsApi.listApplications({ scope: 'enterprise' }),
  });

  const decideMutation = useMutation({
    mutationFn: ({
      id,
      status,
      note,
    }: {
      id: string;
      status: ApplicationStatus;
      note?: string;
    }) => internshipsApi.decideApplication(id, { status, note }),
    onSuccess: (updated) => {
      toast({ title: 'Đã cập nhật trạng thái ứng viên', variant: 'success' });
      setSelected(updated);
      setRejectTarget(null);
      setOfferTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['applications'] });
    },
  });

  const columns: DataColumn<InternshipApplication>[] = [
    {
      key: 'student_name',
      header: 'Ứng viên',
      sortable: true,
      render: (r) => (
        <div>
          <p className="font-medium text-slate-900 dark:text-slate-100">{r.student_name}</p>
          <p className="text-xs text-slate-500">
            {r.student_code} · {r.class_code}
          </p>
        </div>
      ),
    },
    {
      key: 'posting_title',
      header: 'Vị trí ứng tuyển',
      render: (r) => <span className="text-xs font-medium">{r.posting_title}</span>,
    },
    {
      key: 'applied_at',
      header: 'Ngày nộp',
      sortable: true,
      render: (r) => <span className="text-xs tabular-nums">{formatDateTimeVN(r.applied_at)}</span>,
    },
    {
      key: 'status',
      header: 'Trạng thái',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'actions',
      header: 'Thao tác',
      align: 'right',
      render: (r) => (
        <Button variant="outline" size="sm" onClick={() => setSelected(r)}>
          Xem CV & Xử lý
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Ứng viên & Đề nghị giữ chỗ (Offer 72h)"
        description="Doanh nghiệp chỉ xem được CV của sinh viên đã ứng tuyển và đồng ý chia sẻ dữ liệu vào tin của mình."
      />

      <DataTable
        data={apps}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm theo tên sinh viên, MSSV, vị trí..."
        onRowClick={(r) => setSelected(r)}
        selectedRowKey={selected?.id}
      />

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={selected ? `${selected.student_name} (${selected.student_code})` : ''}
        subtitle={selected?.posting_title}
        footer={
          selected &&
          !['REJECTED', 'ACCEPTED', 'WITHDRAWN', 'CONFIRMED_BY_FACULTY'].includes(selected.status) && (
            <>
              <Button variant="danger" onClick={() => setRejectTarget(selected)}>
                Từ chối
              </Button>
              {selected.status !== 'INTERVIEW' && selected.status !== 'RESERVED' && (
                <Button
                  variant="outline"
                  loading={decideMutation.isPending}
                  onClick={() =>
                    decideMutation.mutate({
                      id: selected.id,
                      status: 'INTERVIEW',
                      note: 'Mời phỏng vấn kỹ thuật',
                    })
                  }
                >
                  Mời phỏng vấn
                </Button>
              )}
              {selected.status !== 'RESERVED' && (
                <Button onClick={() => setOfferTarget(selected)}>
                  Gửi Offer giữ chỗ (72h)
                </Button>
              )}
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-5 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-xs text-slate-500">Trạng thái hiện tại</span>
              <StatusBadge status={selected.status} />
            </div>

            <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-1.5">
              <p>
                <span className="text-slate-500">Ngành / Lớp:</span> {selected.program_name} ·{' '}
                {selected.class_code}
              </p>
              <p>
                <span className="text-slate-500">Kỹ năng:</span>{' '}
                {(selected.student_skills ?? []).join(', ') || '—'}
              </p>
              <p>
                <span className="text-slate-500">Thư giới thiệu:</span>{' '}
                {selected.cover_letter || '—'}
              </p>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                CV đính kèm (Chỉ xem theo đơn ứng tuyển)
              </p>
              <FilePreview
                fileId={selected.cv_file_id}
                fileName={selected.cv_file_name}
                subtitle={`Phiên bản v${selected.cv_version}`}
                watermarkText={`CHỈ DÙNG XÉT TUYỂN TẠI ${selected.enterprise_name}`}
              />
            </div>
          </div>
        )}
      </EntityDrawer>

      <ConfirmDialog
        open={Boolean(offerTarget)}
        onOpenChange={(o) => !o && setOfferTarget(null)}
        title="Gửi đề nghị giữ chỗ (Offer 72 giờ)?"
        description={`Sinh viên ${offerTarget?.student_name} sẽ có 72 giờ để xác nhận nhận thực tập tại doanh nghiệp và tạm giữ 1 chỉ tiêu của tin tuyển.`}
        confirmLabel="Gửi Offer 72h"
        loading={decideMutation.isPending}
        onConfirm={() => {
          if (offerTarget) {
            decideMutation.mutate({
              id: offerTarget.id,
              status: 'RESERVED',
              note: 'Doanh nghiệp gửi đề nghị giữ chỗ 72 giờ',
            });
          }
        }}
      />

      <ApprovalModal
        open={Boolean(rejectTarget)}
        onOpenChange={(o) => !o && setRejectTarget(null)}
        title="Từ chối ứng viên"
        description={`Nhập lý do từ chối ứng viên ${rejectTarget?.student_name} để sinh viên chủ động tìm vị trí khác.`}
        confirmLabel="Xác nhận từ chối"
        loading={decideMutation.isPending}
        onSubmit={(reason) => {
          if (rejectTarget) {
            decideMutation.mutate({
              id: rejectTarget.id,
              status: 'REJECTED',
              note: reason,
            });
          }
        }}
      />
    </div>
  );
}
