import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { internshipsApi, type EnrichedPlacement } from './api';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { FormField, Input } from '../../components/ui/input';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateTimeVN, formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';

export function InternshipGradeApproval({ placement, onApproved }: { placement: EnrichedPlacement; onApproved: () => void }) {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [score, setScore] = useState('');
  const [page, setPage] = useState(1);
  const [snapshot, setSnapshot] = useState<{ row: EnrichedPlacement; score: string } | null>(null);
  const { data: history, error, isPending } = useQuery({ queryKey: ['internship-grade-history', placement.id, page], queryFn: () => internshipsApi.internshipGradeHistory(placement.id, page) });
  const approved = placement.internship_grade?.status === 'APPROVED' || history?.data.some((g) => g.status === 'APPROVED');
  const policy = placement.grading_policy;
  const ready =
    (placement.source === 'EXTERNAL' || placement.source === 'PARTNER') &&
    placement.status === 'ACTIVE' &&
    placement.submission?.status === 'VERIFIED' &&
    placement.company_evaluation?.status === 'VERIFIED' &&
    Boolean(policy?.revision) &&
    !approved;
  const mutation = useMutation({
    mutationFn: ({ decision, reason }: { decision: NonNullable<typeof snapshot>; reason: string }) => {
      if (!decision.row.revision || !decision.row.grading_policy?.revision) throw new Error('Cần tải lại lượt thực tập và chính sách trước khi phê duyệt.');
      return internshipsApi.approveInternshipGrade(decision.row.id, { score: decision.score, reason, expected_revision: decision.row.revision, expected_policy_revision: decision.row.grading_policy.revision });
    },
    onSuccess: () => {
      toast({ title: 'Đã phê duyệt điểm Thực tập nội bộ', description: 'Điểm chưa được công bố cho sinh viên.', variant: 'success' });
      setSnapshot(null);
      void queryClient.invalidateQueries({ queryKey: ['placements'] });
      void queryClient.invalidateQueries({ queryKey: ['internship-grade-history'] });
      onApproved();
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });
  return <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
    <h3 className="font-semibold text-sm">3. Phê duyệt điểm Thực tập</h3>
    {policy ? <p>Chính sách v{policy.version} · {policy.credits_tt} tín chỉ TT · Trọng số TT {String(policy.weight_tt)}. Điểm trên phiếu DN đã đối chiếu: {formatScore(placement.company_evaluation?.score)}.</p> : <p>Đợt chưa có chính sách điểm ACTIVE; cần Đào tạo thiết lập trước khi phê duyệt.</p>}
    <p>Điểm TT do Khoa thẩm định trên báo cáo, minh chứng và phiếu DN; quyết định không tự khóa hoặc công bố điểm tổng kết.</p>
    {!approved && <FormField label="Điểm TT phê duyệt (0–10)" required><Input aria-label="Điểm TT phê duyệt" type="number" step="0.01" min={0} max={10} value={score} disabled={!ready} onChange={(e) => setScore(e.target.value)} /></FormField>}
    <Button size="sm" disabled={!ready || !score.trim() || isPending || Boolean(error)} loading={mutation.isPending} onClick={() => setSnapshot({ row: placement, score })}>Phê duyệt điểm TT</Button>
    {!ready && !approved && <p>Cần lượt thực tập đang hoạt động, đúng phiên bản hồ sơ và phiếu DN VERIFIED cùng chính sách có hiệu lực.</p>}
    {error && <p role="alert">{extractApiErrorMessage(error)}</p>}
    {isPending && <p>Đang tải lịch sử phê duyệt...</p>}
    {history?.data.map((grade) => <div key={grade.id} className="space-y-1 rounded-lg border border-slate-200 dark:border-slate-800 p-3">
      <p><StatusBadge status={grade.status} /> · Điểm TT {grade.score == null ? 'Chưa có' : String(grade.score)} · {grade.approved_at ? formatDateTimeVN(grade.approved_at) : 'Chưa phê duyệt'}</p>
      <p>Người duyệt: {grade.approver_name ?? 'Chưa có thông tin người duyệt'}</p>
      {grade.approval_source ? <><p>Hồ sơ v{grade.approval_source.submission_version} · Chính sách v{grade.approval_source.policy_snapshot.version} · Điểm DN {grade.approval_source.company_score}</p><p>Căn cứ: {grade.approval_source.reason}</p></> : <p>Bản ghi này chưa có snapshot căn cứ phê duyệt trong lịch sử.</p>}
    </div>)}
    <Button variant="outline" size="sm" disabled={page === 1 || isPending} onClick={() => setPage(page - 1)}>Lịch sử điểm trước</Button>
    <Button variant="outline" size="sm" disabled={page * 10 >= (history?.meta?.total ?? 0) || isPending} onClick={() => setPage(page + 1)}>Lịch sử điểm sau</Button>
    <ApprovalModal open={Boolean(snapshot)} onOpenChange={(open) => !open && setSnapshot(null)} title="Phê duyệt điểm Thực tập nội bộ"
      description={snapshot ? `${snapshot.row.student_name} · ${snapshot.row.enterprise_name}. Điểm TT: ${snapshot.score}; điểm trên phiếu DN: ${String(snapshot.row.company_evaluation?.score)}; hồ sơ v${snapshot.row.submission?.version}; chính sách v${snapshot.row.grading_policy?.version}. Ghi căn cứ chấm; chưa công bố điểm cho sinh viên.` : undefined}
      confirmLabel="Xác nhận phê duyệt điểm TT" loading={mutation.isPending} onSubmit={(reason) => { if (snapshot) mutation.mutate({ decision: snapshot, reason }); }} />
  </div>;
}
