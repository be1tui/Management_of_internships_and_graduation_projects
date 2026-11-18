import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle } from 'lucide-react';
import { internshipsApi } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import type { ExternalDecision } from '../../features/internships/external-types';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { ExternalCompanyRequest } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { FilePreview } from '../../components/files/FilePreview';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';

export function FacultyExternalRequestsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ExternalCompanyRequest | null>(null);
  const [modalAction, setModalAction] = useState<{
    req: ExternalCompanyRequest;
    decision: ExternalDecision;
  } | null>(null);

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const { data: response, error, isFetching } = useQuery({
    queryKey: ['external-requests', 'faculty', page, search],
    queryFn: () => internshipsApi.listExternalRequests('faculty', { page, page_size: 20, search }),
  });
  const requests = response?.data ?? [];

  const reviewMutation = useMutation({
    mutationFn: ({
      req,
      decision,
      reason,
    }: {
      req: ExternalCompanyRequest;
      decision: ExternalDecision;
      reason: string;
    }) => {
      if (!req.revision) throw new Error('Cần tải lại hồ sơ trước khi quyết định.');
      return internshipsApi.reviewExternalRequest(req.id, { decision, reason, expected_revision: req.revision });
    },
    onSuccess: (updated) => {
      toast({
        title: 'Đã xử lý hồ sơ Doanh nghiệp tự tìm',
        description:
          updated.status === 'APPROVED'
            ? 'Placement ACTIVE đã được tự động tạo cho sinh viên.'
            : undefined,
        variant: 'success',
      });
      setSelected(updated);
      setModalAction(null);
      void queryClient.invalidateQueries({ queryKey: ['external-requests'] });
      void queryClient.invalidateQueries({ queryKey: ['placements'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const columns: DataColumn<ExternalCompanyRequest>[] = [
    {
      key: 'student_name',
      header: 'Sinh viên',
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
      key: 'company_name',
      header: 'Doanh nghiệp tự tìm',
      render: (r) => (
        <div>
          <p className="font-medium">{r.company_name}</p>
          <p className="text-xs text-slate-500">MST: {r.tax_code || 'Không có'}</p>
        </div>
      ),
    },
    {
      key: 'position_name',
      header: 'Vị trí & Thời gian',
      render: (r) => (
        <div className="text-xs">
          <p>{r.position_name}</p>
          <p className="text-slate-500 tabular-nums">
            {formatDateVN(r.start_date)} – {formatDateVN(r.end_date)}
          </p>
        </div>
      ),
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
        <Button size="sm" variant="outline" onClick={() => setSelected(r)}>
          Thẩm định
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Thẩm định hồ sơ Doanh nghiệp tự tìm"
        description="Khi Khoa phê duyệt, Placement ACTIVE sẽ được tạo ngay cho sinh viên; doanh nghiệp tự tìm không được cấp tài khoản."
      />

      <DataTable
        data={requests}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên, tên công ty, mã số thuế..."
        pageSize={20}
        server={{ page, total: response?.meta?.total ?? 0, search, sortKey: null, sortDir: 'asc', isLoading: isFetching, error: error ? extractApiErrorMessage(error) : null, onPageChange: setPage, onSearchChange: (value) => { setSearch(value); setPage(1); }, onSortChange: () => {} }}
      />

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={selected?.company_name ?? ''}
        subtitle={selected ? `${selected.student_name} (${selected.student_code})` : ''}
        footer={
          selected &&
          ['SUBMITTED', 'VERIFYING'].includes(selected.status) && (
            <>
              {selected.status === 'SUBMITTED' ? <Button disabled={reviewMutation.isPending} onClick={() => setModalAction({ req: selected, decision: 'START_VERIFYING' })}>Bắt đầu xác minh</Button> : <>
              <Button
                variant="danger"
                onClick={() => setModalAction({ req: selected, decision: 'REJECT' })}
              >
                Từ chối
              </Button>
              <Button
                variant="outline"
                onClick={() => setModalAction({ req: selected, decision: 'CHANGES_REQUESTED' })}
              >
                Yêu cầu bổ sung
              </Button>
              <Button disabled={reviewMutation.isPending} onClick={() => setModalAction({ req: selected, decision: 'APPROVE' })}>
                Duyệt & Kích hoạt Placement
              </Button>
              </>}
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Trạng thái hồ sơ</span>
              <StatusBadge status={selected.status} />
            </div>

            {selected.matched_existing_enterprise_id && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/40 p-3 text-amber-900 dark:text-amber-200">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  Hệ thống phát hiện Mã số thuế trùng với doanh nghiệp đã tồn tại trong CSDL. Không tạo trùng bản ghi doanh nghiệp mới.
                </span>
              </div>
            )}

            <div className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 space-y-1.5 leading-relaxed">
              <p>
                <strong>MST:</strong> {selected.tax_code || '—'} · <strong>Website:</strong>{' '}
                {selected.website || '—'}
              </p>
              <p>
                <strong>Địa chỉ:</strong> {selected.address}
              </p>
              <p>
                <strong>Người hướng dẫn:</strong> {selected.contact_name} ({selected.contact_position}) ·{' '}
                {selected.contact_phone} · {selected.contact_email}
              </p>
              <p>
                <strong>Mô tả công việc:</strong> {selected.job_description}
              </p>
            </div>

            <p>Đợt: {selected.offering_name} · Thời gian: {formatDateVN(selected.start_date)} – {formatDateVN(selected.end_date)} · Hình thức: {selected.work_mode ?? 'Chưa được ghi nhận'}</p>
            <p>Cam kết: {selected.privacy_notice_version ?? 'Chưa được ghi nhận'} · {selected.privacy_consent_at ? formatDateVN(selected.privacy_consent_at) : 'Chưa được ghi nhận'}</p>
            {selected.decision_reason && <p>Quyết định gần nhất: {selected.decision_reason}</p>}
            <FilePreview fileId={selected.evidence_file_id} fileName={selected.evidence_file_name} mimeType={selected.evidence_mime_type} sizeBytes={selected.evidence_size_bytes} />
          </div>
        )}
      </EntityDrawer>

      <ApprovalModal
        open={Boolean(modalAction)}
        onOpenChange={(o) => !o && setModalAction(null)}
        title={
          ({ START_VERIFYING: 'Bắt đầu xác minh hồ sơ DN tự tìm', APPROVE: 'Duyệt và kích hoạt vị trí thực tập', REJECT: 'Từ chối hồ sơ DN tự tìm', CHANGES_REQUESTED: 'Yêu cầu bổ sung hồ sơ DN tự tìm' })[modalAction?.decision ?? 'START_VERIFYING']
        }
        description={modalAction ? `${modalAction.req.student_name} · ${modalAction.req.company_name}. Ghi căn cứ xác minh; doanh nghiệp tự tìm không được cấp tài khoản.` : undefined}
        confirmLabel="Gửi quyết định"
        loading={reviewMutation.isPending}
        onSubmit={(reason) => {
          if (modalAction) {
            reviewMutation.mutate({
              req: modalAction.req,
              decision: modalAction.decision,
              reason,
            });
          }
        }}
      />
    </div>
  );
}
