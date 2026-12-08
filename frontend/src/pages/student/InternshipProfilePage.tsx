import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, CheckCircle2, FileCheck2, Link2, Plus, Trash2 } from 'lucide-react';
import { internshipsApi } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateVN, formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge, UnverifiedBadge } from '../../components/common/StatusBadge';
import { EmptyState } from '../../components/common/EmptyState';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { FilePreview } from '../../components/files/FilePreview';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';

export function InternshipProfilePage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [placementId, setPlacementId] = useState('');
  const [formRevision, setFormRevision] = useState<string>();
  const [historyPage, setHistoryPage] = useState(1);
  const { data: response, isLoading, error: listError } = useQuery({
    queryKey: ['placements', 'student', page],
    queryFn: () => internshipsApi.placementPage('student', { page, page_size: 10 }),
  });
  const placements = response?.data ?? [];
  const activePlacement = placements.find((p) => p.id === placementId) ?? (placements.length === 1 ? placements[0] : null);
  const { data: history, error: historyError } = useQuery({ queryKey: ['internship-history', activePlacement?.id, historyPage], queryFn: () => internshipsApi.submissionHistory(activePlacement!.id, 'student', historyPage), enabled: Boolean(activePlacement) });

  const [reportFiles, setReportFiles] = useState<UploadedFileItem[]>([]);
  const [evalFiles, setEvalFiles] = useState<UploadedFileItem[]>([]);
  const [evidenceFiles, setEvidenceFiles] = useState<UploadedFileItem[]>([]);
  const [evidenceTypes, setEvidenceTypes] = useState<Record<string, 'PHOTO' | 'PRODUCT' | 'CERTIFICATE'>>({});
  const [suggestedScore, setSuggestedScore] = useState('');
  const [evidences, setEvidences] = useState<
    Array<{
      evidence_type: 'PHOTO' | 'PRODUCT' | 'CERTIFICATE' | 'DOCUMENT_LINK';
      url: string;
      description: string;
    }>
  >([]);

  const submitMutation = useMutation({
    mutationFn: () => {
      const hasPartnerEval =
        activePlacement?.source === 'PARTNER' &&
        (activePlacement.company_evaluation?.status === 'SUBMITTED' ||
          activePlacement.company_evaluation?.status === 'VERIFIED');
      if (!activePlacement || !formRevision || !reportFiles[0] || (!hasPartnerEval && !evalFiles[0])) {
        throw new Error('Chọn lượt thực tập và đủ tài liệu đã quét đạt.');
      }
      if (evidenceFiles.some((file) => !evidenceTypes[file.file_id])) throw new Error('Chọn loại cho từng tệp minh chứng.');
      return internshipsApi.submitFinalInternship(activePlacement.id, {
        expected_revision: formRevision,
        report_file_id: reportFiles[0].file_id,
        evidences: [...evidences.map((e) => ({
          evidence_type: e.evidence_type,
          url: e.url || undefined,
          description: e.description || undefined,
        })), ...evidenceFiles.map((file) => ({ evidence_type: evidenceTypes[file.file_id], file_id: file.file_id }))],
        evaluation_file_id: evalFiles[0]?.file_id ?? null,
        evaluation_score: suggestedScore.trim() === '' ? null : suggestedScore,
      });
    },
    onSuccess: () => {
      toast({
        title: 'Đã nộp bộ hồ sơ Thực tập cuối kỳ',
        description: 'Khoa sẽ kiểm tra tính hợp lệ của báo cáo, minh chứng và phiếu đánh giá.',
        variant: 'success',
      });
      setReportFiles([]);
      setEvalFiles([]);
      setEvidenceFiles([]); setEvidences([]); setSuggestedScore(''); setFormRevision(undefined);
      void queryClient.invalidateQueries({ queryKey: ['internship-history'] });
      void queryClient.invalidateQueries({ queryKey: ['placements'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  if (isLoading) {
    return <div className="h-48 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />;
  }

  if (listError) return <p role="alert">{extractApiErrorMessage(listError)}</p>;
  const selector = <div className="flex flex-wrap items-center gap-3">
    <Select aria-label="Lượt thực tập" value={activePlacement?.id ?? ''} disabled={submitMutation.isPending} onChange={(e) => { setPlacementId(e.target.value); setReportFiles([]); setEvalFiles([]); setEvidenceFiles([]); setEvidences([]); setSuggestedScore(''); setFormRevision(undefined); setHistoryPage(1); }}>
      <option value="">Chọn lượt thực tập để xem hồ sơ</option>
      {placements.map((p) => <option key={p.id} value={p.id}>{p.offering_name} · {p.enterprise_name} · {p.status}</option>)}
    </Select>
    <Button variant="outline" disabled={page === 1} onClick={() => { setPage(page - 1); setPlacementId(''); setFormRevision(undefined); setReportFiles([]); setEvalFiles([]); setEvidenceFiles([]); setEvidences([]); setSuggestedScore(''); setHistoryPage(1); }}>Trang trước</Button>
    <Button variant="outline" disabled={page * 10 >= (response?.meta?.total ?? 0)} onClick={() => { setPage(page + 1); setPlacementId(''); setFormRevision(undefined); setReportFiles([]); setEvalFiles([]); setEvidenceFiles([]); setEvidences([]); setSuggestedScore(''); setHistoryPage(1); }}>Trang sau</Button>
  </div>;

  if (!activePlacement) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Hồ sơ Thực tập cuối kỳ"
          description="Thực tập chỉ nộp MỘT bộ hồ sơ cuối kỳ sau khi có đơn vị tiếp nhận ACTIVE."
        />
        <EmptyState
          title={placements.length ? 'Chọn lượt thực tập để xem hồ sơ' : 'Bạn chưa có đơn vị thực tập'}
          description="Hãy ứng tuyển vào Doanh nghiệp liên kết hoặc nộp hồ sơ Doanh nghiệp tự tìm để được Khoa kích hoạt Placement."
        />
        {selector}
      </div>
    );
  }

  const sub = activePlacement.submission;
  const companyEval = activePlacement.company_evaluation;
  const grade = activePlacement.internship_grade;
  const hasPartnerCompanyEval =
    activePlacement.source === 'PARTNER' &&
    (companyEval?.status === 'SUBMITTED' || companyEval?.status === 'VERIFIED');

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ Thực tập cuối kỳ"
        description="Quy định: Không có báo cáo thực tập theo tuần. Sinh viên chỉ nộp 1 bộ hồ sơ tổng kết gồm 3 thành phần bên dưới."
        actions={<StatusBadge status={activePlacement.status} />}
      />
      {selector}

      {/* Placement summary */}
      <Card>
        <CardContent className="p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Đơn vị thực tập</p>
            <p className="mt-1 font-semibold flex items-center gap-1.5">
              <Building2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400 shrink-0" />
              <span>{activePlacement.enterprise_name}</span>
            </p>
            <p className="text-xs text-slate-500 mt-0.5">
              Nguồn: {activePlacement.source === 'PARTNER' ? 'Đối tác liên kết' : 'DN tự tìm'}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Vị trí & Người hướng dẫn</p>
            <p className="mt-1 font-medium">{activePlacement.position_name}</p>
            <p className="text-xs text-slate-500 mt-0.5">
              {activePlacement.supervisor_name || 'Chưa cập nhật'}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Thời gian thực tập</p>
            <p className="mt-1 font-medium tabular-nums">
              {formatDateVN(activePlacement.start_date)} – {formatDateVN(activePlacement.end_date)}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Điểm Thực tập đã công bố</p>
            <p className="mt-1 text-lg font-bold text-indigo-600 dark:text-indigo-400 tabular-nums">
              {formatScore(grade?.score)}
            </p>
          </div>
        </CardContent>
      </Card>

      {/* Current submission view */}
      {sub && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <FileCheck2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <h2 className="text-sm font-semibold">Bộ hồ sơ đã nộp (Phiên bản v{sub.version})</h2>
            </div>
            <StatusBadge status={sub.status} />
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                1. Báo cáo tổng kết thực tập
              </p>
              <FilePreview fileId={sub.report_file_id} fileName={sub.report_file_name} sizeBytes={sub.report_size_bytes} mimeType={sub.report_mime_type} />
            </div>

            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                2. Minh chứng hoàn thành ({sub.evidences.length})
              </p>
              <div className="space-y-2">
                {sub.evidences.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-slate-800 dark:text-slate-200">
                        [{ev.evidence_type}]
                      </span>{' '}
                      <span>{ev.description || ev.file_name || ev.url}</span>
                    </div>
                    {ev.url && (
                      <a
                        href={ev.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline"
                      >
                        <Link2 className="h-3.5 w-3.5" />
                        Mở liên kết
                      </a>
                    )}
                    {ev.file_id && <FilePreview fileId={ev.file_id} fileName={ev.file_name ?? 'Tệp minh chứng'} mimeType={ev.mime_type} sizeBytes={ev.size_bytes} />}
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  3. Phiếu đánh giá của Doanh nghiệp
                </p>
                <div className="flex items-center gap-2">
                  {companyEval && <StatusBadge status={companyEval.status} />}
                  {companyEval?.uploaded_by_role === 'STUDENT' &&
                    companyEval.status !== 'VERIFIED' && <UnverifiedBadge />}
                </div>
              </div>
              {companyEval ? (
                <div className="space-y-2">
                  <FilePreview
                    fileId={companyEval.signed_file_id}
                    mimeType={companyEval.signed_mime_type}
                    sizeBytes={companyEval.signed_size_bytes}
                    fileName={companyEval.signed_file_name}
                    subtitle={`Điểm tự khai trên phiếu: ${companyEval.self_declared_score ?? 'Chưa khai'} · Chưa phải điểm chính thức`}
                  />
                  {companyEval.evaluator_notes && (
                    <p className="text-xs text-slate-600 dark:text-slate-300">
                      Nhận xét DN: {companyEval.evaluator_notes}
                    </p>
                  )}
                </div>
              ) : (
                <p className="text-xs text-slate-500">
                  {activePlacement.source === 'PARTNER'
                    ? 'Doanh nghiệp liên kết sẽ chấm điểm trực tiếp trên cổng Doanh nghiệp.'
                    : 'Chưa có bản scan phiếu đánh giá có dấu đỏ của DN.'}
                </p>
              )}
            </div>

            {sub.review_note && (
              <div className="rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/40 p-3 text-xs text-amber-900 dark:text-amber-200">
                <strong>Phản hồi của Khoa:</strong> {sub.review_note}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Submit / Resubmit form when allowed */}
      {activePlacement.status === 'ACTIVE' &&
        (activePlacement.source === 'EXTERNAL' || activePlacement.source === 'PARTNER') &&
        (!sub || sub.status === 'CHANGES_REQUESTED') && (
        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">
              {sub ? 'Nộp lại bộ hồ sơ cuối kỳ theo yêu cầu chỉnh sửa' : 'Nộp bộ hồ sơ Thực tập cuối kỳ'}
            </h2>
          </CardHeader>
          <CardContent className="space-y-5">
            <FileUploadDropzone
              category="REPORT"
              label="1. Báo cáo tổng kết thực tập (PDF hoặc DOCX)"
              files={reportFiles}
              onChange={(files) => { setFormRevision((rev) => rev ?? activePlacement.revision); setReportFiles(files); }}
            />

            <div className="space-y-3">
              <FileUploadDropzone category="WEEKLY_EVIDENCE" label="2. Tệp minh chứng hoàn thành thực tập" multiple files={evidenceFiles} onChange={(files) => { setFormRevision((rev) => rev ?? activePlacement.revision); setEvidenceFiles(files); }} />
              {evidenceFiles.map((file) => <FormField key={file.file_id} label={`Loại minh chứng ${file.name}`} required><Select aria-label={`Loại minh chứng ${file.name}`} value={evidenceTypes[file.file_id] ?? ''} onChange={(e) => setEvidenceTypes((current) => ({ ...current, [file.file_id]: e.target.value as 'PHOTO' | 'PRODUCT' | 'CERTIFICATE' }))}><option value="">Chọn loại minh chứng</option><option value="PHOTO">Ảnh minh chứng</option><option value="PRODUCT">Sản phẩm</option><option value="CERTIFICATE">Giấy xác nhận</option></Select></FormField>)}
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium">2. Minh chứng kèm theo (link sản phẩm / chứng nhận)</span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setEvidences((prev) => [
                      ...prev,
                      { evidence_type: 'DOCUMENT_LINK', url: '', description: '' },
                    ])
                  }
                >
                  <Plus className="h-3.5 w-3.5" />
                  Thêm minh chứng
                </Button>
              </div>
              {evidences.map((ev, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-1 sm:grid-cols-12 gap-2 rounded-lg border border-slate-200 dark:border-slate-800 p-3"
                >
                  <div className="sm:col-span-3">
                    <Select
                      value={ev.evidence_type}
                      onChange={(e) =>
                        setEvidences((prev) =>
                          prev.map((x, i) =>
                            i === idx
                              ? {
                                  ...x,
                                  evidence_type: e.target.value as typeof ev.evidence_type,
                                }
                              : x,
                          ),
                        )
                      }
                    >
                      <option value="PRODUCT">Sản phẩm</option>
                      <option value="CERTIFICATE">Giấy xác nhận</option>
                      <option value="PHOTO">Ảnh minh chứng</option>
                      <option value="DOCUMENT_LINK">Liên kết tài liệu</option>
                    </Select>
                  </div>
                  <div className="sm:col-span-4">
                    <Input
                      placeholder="https://..."
                      value={ev.url}
                      onChange={(e) =>
                        setEvidences((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, url: e.target.value } : x)),
                        )
                      }
                    />
                  </div>
                  <div className="sm:col-span-4">
                    <Input
                      placeholder="Mô tả ngắn minh chứng"
                      value={ev.description}
                      onChange={(e) =>
                        setEvidences((prev) =>
                          prev.map((x, i) =>
                            i === idx ? { ...x, description: e.target.value } : x,
                          ),
                        )
                      }
                    />
                  </div>
                  <div className="sm:col-span-1 flex items-center justify-end">
                    <button
                      type="button"
                      aria-label="Xóa minh chứng"
                      onClick={() => setEvidences((prev) => prev.filter((_, i) => i !== idx))}
                      className="rounded p-2 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-medium">
                  3. Phiếu đánh giá của Doanh nghiệp{' '}
                  {hasPartnerCompanyEval
                    ? '(DN liên kết đã nộp trực tiếp trên hệ thống)'
                    : '(bắt buộc với DN tự tìm; hoặc tải bổ sung nếu DN liên kết chưa nộp)'}
                </span>
                {!hasPartnerCompanyEval && <UnverifiedBadge />}
              </div>
              {hasPartnerCompanyEval ? (
                <p className="text-xs text-emerald-700 dark:text-emerald-300">
                  Doanh nghiệp liên kết đã gửi phiếu đánh giá ({companyEval?.status}). Bạn chỉ cần nộp Báo cáo tổng kết và Minh chứng hoàn thành.
                </p>
              ) : (
                <>
                  <p className="text-xs text-slate-500">
                    Phiếu do sinh viên tải lên sẽ ở trạng thái "Chưa xác minh". Điểm tự khai không được dùng làm điểm chính thức.
                  </p>
                  <FileUploadDropzone
                    category="COMPANY_FORM"
                    label="Bản scan phiếu đánh giá có dấu/chữ ký DN"
                    files={evalFiles}
                    onChange={(files) => { setFormRevision((rev) => rev ?? activePlacement.revision); setEvalFiles(files); }}
                  />
                  {evalFiles.length > 0 && (
                    <FormField label="Điểm ghi trên phiếu đánh giá (0–10)">
                      <Input
                        type="number"
                        step="0.1"
                        min={0}
                        max={10}
                        value={suggestedScore}
                        onChange={(e) => setSuggestedScore(e.target.value)}
                        className="w-40"
                      />
                    </FormField>
                  )}
                </>
              )}
            </div>

            <div className="flex justify-end">
              <Button
                disabled={
                  reportFiles.length === 0 ||
                  (!hasPartnerCompanyEval && evalFiles.length === 0) ||
                  evidenceFiles.length + evidences.length === 0 ||
                  evidenceFiles.some((file) => !evidenceTypes[file.file_id])
                }
                loading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                <CheckCircle2 className="h-4 w-4" />
                Nộp bộ hồ sơ Thực tập cuối kỳ
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
      <Card><CardHeader><h2 className="text-sm font-semibold">Lịch sử bộ hồ sơ cuối kỳ</h2></CardHeader><CardContent className="space-y-3">
        {historyError && <p role="alert">{extractApiErrorMessage(historyError)}</p>}
        {history?.data.map((version) => <div key={version.id} className="space-y-2"><p>Phiên bản v{version.version} · <StatusBadge status={version.status} /></p><FilePreview fileId={version.report_file_id} fileName={version.report_file_name} mimeType={version.report_mime_type} sizeBytes={version.report_size_bytes} />{version.review_note && <p>{version.review_note}</p>}{version.company_evaluation && <FilePreview fileId={version.company_evaluation.signed_file_id} fileName={version.company_evaluation.signed_file_name} mimeType={version.company_evaluation.signed_mime_type} />}</div>)}
        <Button variant="outline" size="sm" disabled={historyPage === 1} onClick={() => setHistoryPage(historyPage - 1)}>Lịch sử trước</Button>
        <Button variant="outline" size="sm" disabled={historyPage * 10 >= (history?.meta?.total ?? 0)} onClick={() => setHistoryPage(historyPage + 1)}>Lịch sử sau</Button>
      </CardContent></Card>
    </div>
  );
}
