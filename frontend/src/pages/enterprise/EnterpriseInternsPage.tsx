import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { internshipsApi, type EnrichedPlacement } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateVN, formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { FormField, Input, Textarea } from '../../components/ui/input';

export function EnterpriseInternsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<EnrichedPlacement | null>(null);
  const [score, setScore] = useState('');
  const [notes, setNotes] = useState('');
  const [signedFiles, setSignedFiles] = useState<UploadedFileItem[]>([]);

  const { data: placements = [] } = useQuery({
    queryKey: ['placements', 'enterprise'],
    queryFn: () => internshipsApi.listPlacements('enterprise'),
  });

  const readySignedFile = signedFiles[0];

  const evalMutation = useMutation({
    mutationFn: () =>
      internshipsApi.submitCompanyEvaluation(selected!.id, {
        score: Number(score),
        evaluator_notes: notes,
        signed_file_id: readySignedFile?.file_id,
      }),
    onSuccess: () => {
      toast({
        title: 'Đã gửi phiếu đánh giá thực tập cuối kỳ',
        description: 'Khoa sẽ kiểm tra và chốt điểm Thực tập cho sinh viên.',
        variant: 'success',
      });
      setSelected(null);
      setScore('');
      setNotes('');
      setSignedFiles([]);
      void queryClient.invalidateQueries({ queryKey: ['placements'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const isEvalLocked =
    selected?.company_evaluation?.status === 'SUBMITTED' ||
    selected?.company_evaluation?.status === 'VERIFIED';

  const columns: DataColumn<EnrichedPlacement>[] = [
    {
      key: 'student_name',
      header: 'Sinh viên',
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
      key: 'position_name',
      header: 'Vị trí thực tập',
      render: (r) => <span className="text-xs">{r.position_name}</span>,
    },
    {
      key: 'period',
      header: 'Thời gian',
      render: (r) => (
        <span className="text-xs tabular-nums">
          {formatDateVN(r.start_date)} – {formatDateVN(r.end_date)}
        </span>
      ),
    },
    {
      key: 'evaluation',
      header: 'Đánh giá cuối kỳ',
      render: (r) =>
        r.company_evaluation ? (
          <div className="flex items-center gap-2">
            <StatusBadge status={r.company_evaluation.status} />
            <span className="text-xs font-semibold tabular-nums">
              {formatScore(r.company_evaluation.score)}
            </span>
          </div>
        ) : (
          <StatusBadge status="PENDING" customLabel="Chưa chấm" />
        ),
    },
    {
      key: 'actions',
      header: 'Thao tác',
      align: 'right',
      render: (r) => (
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            setSelected(r);
            setScore(r.company_evaluation?.score != null ? String(r.company_evaluation.score) : '');
            setNotes(r.company_evaluation?.evaluator_notes ?? '');
            setSignedFiles([]);
          }}
        >
          Chấm đánh giá cuối kỳ
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Sinh viên đang thực tập & Đánh giá cuối kỳ"
        description="Thực tập không yêu cầu nhận xét hàng tuần. Doanh nghiệp chỉ gửi một phiếu đánh giá tổng kết vào cuối đợt."
      />

      <DataTable
        data={placements}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên đang thực tập..."
      />

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Đánh giá thực tập: ${selected?.student_name ?? ''}`}
        subtitle={selected ? `${selected.student_code} · ${selected.position_name}` : ''}
        footer={
          selected && (
            <>
              <Button variant="outline" onClick={() => setSelected(null)}>
                Đóng
              </Button>
              <Button
                disabled={
                  isEvalLocked ||
                  !notes.trim() ||
                  notes.trim().length < 5 ||
                  score === '' ||
                  Number.isNaN(Number(score)) ||
                  !readySignedFile
                }
                loading={evalMutation.isPending}
                onClick={() => evalMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {isEvalLocked ? 'Đã gửi phiếu đánh giá' : 'Gửi phiếu đánh giá cuối kỳ'}
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-4">
            <FormField label="Điểm đánh giá (thang 0 – 10)" required>
              <Input
                type="number"
                step="0.1"
                min={0}
                max={10}
                disabled={isEvalLocked}
                value={score}
                onChange={(e) => setScore(e.target.value)}
                className="w-40"
              />
            </FormField>
            <FormField label="Nhận xét năng lực, thái độ & kết quả công việc (tối thiểu 5 ký tự)" required>
              <Textarea
                rows={5}
                disabled={isEvalLocked}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Đánh giá mức độ hoàn thành nhiệm vụ, tác phong làm việc nhóm, kỹ năng chuyên môn..."
              />
            </FormField>
            <FileUploadDropzone
              category="COMPANY_FORM"
              label="Phiếu đánh giá có chữ ký/dấu của doanh nghiệp (Bắt buộc) *"
              files={signedFiles}
              onChange={setSignedFiles}
            />
            {!isEvalLocked && !readySignedFile && (
              <p className="text-xs text-amber-600 dark:text-amber-400">
                Bắt buộc tải lên tệp phiếu đánh giá đã ký/đóng dấu (trạng thái READY) trước khi gửi.
              </p>
            )}
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
