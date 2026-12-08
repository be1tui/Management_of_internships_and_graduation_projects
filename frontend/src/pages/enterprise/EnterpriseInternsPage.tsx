import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2 } from 'lucide-react';
import { internshipsApi, type EnrichedPlacement } from '../../features/internships/api';
import { computeRubricScore } from '../../lib/business-rules';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateVN, formatScore } from '../../lib/format';
import { VINH_COMPANY_RUBRIC_A11 } from '../../lib/vinh-rubrics';
import { useToast } from '../../hooks/use-toast';
import type { RubricCriterionItem } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { RubricForm } from '../../components/forms/RubricForm';
import { PrintableEvaluationSheet } from '../../components/print/PrintableEvaluationSheet';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { FormField, Textarea } from '../../components/ui/input';

export function EnterpriseInternsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<EnrichedPlacement | null>(null);
  const [rubric, setRubric] = useState<RubricCriterionItem[]>(VINH_COMPANY_RUBRIC_A11);
  const [notes, setNotes] = useState('');
  const [outstandingAchievements, setOutstandingAchievements] = useState('');
  const [limitations, setLimitations] = useState('');
  const [signedFiles, setSignedFiles] = useState<UploadedFileItem[]>([]);

  const { data: placements = [] } = useQuery({
    queryKey: ['placements', 'enterprise'],
    queryFn: () => internshipsApi.listPlacements('enterprise'),
  });

  const readySignedFile = signedFiles[0];
  const computedScore = computeRubricScore(rubric);

  const evalMutation = useMutation({
    mutationFn: () =>
      internshipsApi.submitCompanyEvaluation(selected!.id, {
        score: computedScore,
        evaluator_notes: notes.trim(),
        signed_file_id: readySignedFile?.file_id,
        rubric_items: rubric,
        outstanding_achievements: outstandingAchievements.trim() || undefined,
        limitations: limitations.trim() || undefined,
      }),
    onSuccess: () => {
      toast({
        title: 'Đã gửi phiếu đánh giá thực tập A1.1',
        description: 'Khoa sẽ kiểm tra và chốt điểm Thực tập (30%) cho sinh viên.',
        variant: 'success',
      });
      setSelected(null);
      setNotes('');
      setOutstandingAchievements('');
      setLimitations('');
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
      header: 'Phiếu A1.1',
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
            const savedItems = r.company_evaluation?.rubric_json?.items;
            setRubric(
              savedItems && savedItems.length > 0 ? savedItems : VINH_COMPANY_RUBRIC_A11,
            );
            setNotes(r.company_evaluation?.evaluator_notes ?? '');
            setOutstandingAchievements(
              r.company_evaluation?.rubric_json?.outstanding_achievements ?? '',
            );
            setLimitations(r.company_evaluation?.rubric_json?.limitations ?? '');
            setSignedFiles([]);
          }}
        >
          {r.company_evaluation ? 'Xem phiếu A1.1' : 'Chấm phiếu A1.1'}
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Sinh viên đang thực tập & Đánh giá Cơ sở thực tập (Phiếu A1.1)"
        description="Chấm nhị phân Đạt (1,0đ) / Không đạt (0đ) trên 2 nhiệm vụ trọng tâm (6 chỉ báo CLO*) và Đạo đức nghề nghiệp (4 chỉ báo) — tổng điểm tự động 0–10."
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
        title={`Phiếu A1.1 — Cơ sở thực tập: ${selected?.student_name ?? ''}`}
        subtitle={selected ? `${selected.student_code} · ${selected.position_name}` : ''}
        widthClass="max-w-2xl"
        footer={
          selected && (
            <>
              <PrintableEvaluationSheet
                sheetCode="A1.1"
                studentName={selected.student_name}
                studentCode={selected.student_code}
                topicOrUnit={selected.enterprise_name}
                evaluatorName={selected.company_evaluation?.evaluator_name}
                items={rubric}
                comments={notes}
                extraNotes={[
                  { label: 'Thành tích nổi bật', value: outstandingAchievements },
                  { label: 'Hạn chế đáng lưu ý', value: limitations },
                ]}
              />
              <Button variant="outline" onClick={() => setSelected(null)}>
                Đóng
              </Button>
              <Button
                disabled={isEvalLocked || notes.trim().length < 5 || !readySignedFile}
                loading={evalMutation.isPending}
                onClick={() => evalMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {isEvalLocked
                  ? 'Đã gửi phiếu A1.1'
                  : `Gửi phiếu A1.1 (${formatScore(computedScore)} điểm)`}
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-4">
            <RubricForm
              items={rubric}
              onChange={setRubric}
              readOnly={isEvalLocked}
              mode="binary"
              title="Phiếu đánh giá A1.1 (2 Nhiệm vụ CLO* + Đạo đức nghề nghiệp)"
            />
            <FormField label="Thành tích nổi bật (tùy chọn)">
              <Textarea
                rows={2}
                disabled={isEvalLocked}
                value={outstandingAchievements}
                onChange={(e) => setOutstandingAchievements(e.target.value)}
                placeholder="Ghi nhận đóng góp nổi bật của sinh viên tại đơn vị..."
              />
            </FormField>
            <FormField label="Hạn chế đáng lưu ý (tùy chọn)">
              <Textarea
                rows={2}
                disabled={isEvalLocked}
                value={limitations}
                onChange={(e) => setLimitations(e.target.value)}
                placeholder="Điểm cần khắc phục về chuyên môn hoặc tác phong..."
              />
            </FormField>
            <FormField label="Nhận xét tổng hợp của cơ sở thực tập (tối thiểu 5 ký tự)" required>
              <Textarea
                rows={3}
                disabled={isEvalLocked}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Đánh giá mức độ hoàn thành nhiệm vụ, tác phong làm việc nhóm, kỹ năng chuyên môn..."
              />
            </FormField>
            <FileUploadDropzone
              category="COMPANY_FORM"
              label="Phiếu đánh giá A1.1 có chữ ký/dấu của doanh nghiệp (Bắt buộc) *"
              files={signedFiles}
              onChange={setSignedFiles}
            />
            {!isEvalLocked && !readySignedFile && (
              <p className="text-xs text-amber-600 dark:text-amber-400">
                Bắt buộc tải lên bản scan/PDF phiếu đánh giá có chữ ký hoặc dấu đơn vị trước khi gửi.
              </p>
            )}
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
