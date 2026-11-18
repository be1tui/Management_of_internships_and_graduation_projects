import React, { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Info } from 'lucide-react';
import { internshipsApi } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { FilePreview } from '../../components/files/FilePreview';
import { externalCompanySchema, type ExternalCompanyValues } from '../../lib/validators';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select, Textarea } from '../../components/ui/input';

export function ExternalCompanyPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [evidenceFiles, setEvidenceFiles] = useState<UploadedFileItem[]>([]);
  const [enrollmentId, setEnrollmentId] = useState('');
  const [replacesId, setReplacesId] = useState<string>();
  const [page, setPage] = useState(1);
  const { data: enrollments = [], error: enrollmentError } = useQuery({ queryKey: ['external-enrollments'], queryFn: () => internshipsApi.externalEnrollments() });

  const { data: response, error: listError, isPending: listPending } = useQuery({
    queryKey: ['external-requests', 'student', page],
    queryFn: () => internshipsApi.listExternalRequests('student', { page, page_size: 10 }),
  });
  const requests = response?.data ?? [];

  const {
    register,
    handleSubmit,
    trigger,
    reset,
    formState: { errors },
  } = useForm<ExternalCompanyValues>({
    resolver: zodResolver(externalCompanySchema),
    defaultValues: {
      company_name: '',
      tax_code: '',
      website: '',
      address: '',
      contact_name: '',
      contact_position: '',
      contact_email: '',
      contact_phone: '',
      position_name: '',
      work_mode: 'ONSITE',
      job_description: '',
      start_date: '',
      end_date: '',
      privacy_consent: false,
    },
  });

  const createMutation = useMutation({
    mutationFn: (values: ExternalCompanyValues) => {
      if (!enrollmentId || !evidenceFiles[0]) throw new Error('Chọn lượt học và tải giấy tiếp nhận đã quét đạt.');
      return internshipsApi.createExternalRequest({
        ...values,
        enrollment_id: enrollmentId,
        evidence_file_id: evidenceFiles[0].file_id,
        privacy_notice_version: 'external-placement-v1',
        replaces_request_id: replacesId,
      });
    },
    onSuccess: () => {
      toast({
        title: 'Đã gửi hồ sơ Doanh nghiệp tự tìm',
        description: 'Khoa sẽ xác minh giấy tiếp nhận và thông tin người hướng dẫn.',
        variant: 'success',
      });
      reset();
      setEvidenceFiles([]);
      setStep(1);
      setPage(1);
      setReplacesId(undefined);
      void queryClient.invalidateQueries({ queryKey: ['external-requests'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const handleNext = async () => {
    if (step === 1) {
      if (!enrollmentId) { toast({ title: 'Chọn lượt học đang hoạt động', variant: 'warning' }); return; }
      const ok = await trigger(['company_name', 'address']);
      if (ok) setStep(2);
    } else if (step === 2) {
      if (evidenceFiles.length === 0) {
        toast({ title: 'Vui lòng tải lên minh chứng tiếp nhận thực tập', variant: 'warning' });
        return;
      }
      setStep(3);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Đăng ký Doanh nghiệp tự tìm"
        description="Nộp hồ sơ đơn vị thực tập ngoài danh sách đối tác để Khoa thẩm định và kích hoạt Placement."
      />

      <div className="flex items-start gap-3 rounded-xl border border-indigo-200 dark:border-indigo-900/70 bg-indigo-50/70 dark:bg-indigo-950/30 p-4 text-xs text-indigo-900 dark:text-indigo-200">
        <Info className="h-4 w-4 mt-0.5 shrink-0" />
        <p className="leading-relaxed">
          <strong>Quy tắc nghiệp vụ:</strong> Doanh nghiệp tự tìm <strong>không được cấp tài khoản</strong> trên hệ thống. Toàn bộ quy trình xác minh thực hiện qua minh chứng hợp đồng/giấy tiếp nhận và kiểm tra của Khoa; cuối kỳ sinh viên nộp phiếu đánh giá có chữ ký/dấu của doanh nghiệp để Khoa xác minh.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader>
            <h2 className="text-sm font-semibold">
              Biểu mẫu đề nghị (Bước {step}/3)
            </h2>
            <div className="flex items-center gap-1.5 text-xs">
              {[1, 2, 3].map((n) => (
                <span
                  key={n}
                  className={`rounded-md px-2 py-0.5 font-medium ${
                    step === n
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-100 dark:bg-slate-800 text-slate-500'
                  }`}
                >
                  Bước {n}
                </span>
              ))}
            </div>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={handleSubmit((vals) => {
                createMutation.mutate(vals);
              })}
              className="space-y-4"
            >
              {step === 1 && (
                <>
                  <FormField label="Lượt học / đợt thực tập" required>
                    <Select aria-label="Lượt học / đợt thực tập" value={enrollmentId} disabled={Boolean(replacesId)} onChange={(e) => setEnrollmentId(e.target.value)}>
                      <option value="">Chọn lượt học đang hoạt động</option>
                      {enrollments.map((e) => <option key={e.id} value={e.id}>{e.offering_name} ({formatDateVN(e.start_at)} – {formatDateVN(e.end_at)})</option>)}
                    </Select>
                  </FormField>
                  {enrollmentError && <p role="alert">{extractApiErrorMessage(enrollmentError)}</p>}
                  {replacesId && <p className="text-xs">Đang gửi hồ sơ bổ sung mới; hồ sơ và quyết định trước sẽ được giữ trong lịch sử.</p>}
                  <FormField label="Tên pháp lý doanh nghiệp" error={errors.company_name?.message} required>
                    <Input placeholder="vd: Công ty TNHH Công nghệ..." {...register('company_name')} />
                  </FormField>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <FormField label="Mã số thuế" error={errors.tax_code?.message}>
                      <Input placeholder="vd: 0108899123" {...register('tax_code')} />
                    </FormField>
                    <FormField label="Website" error={errors.website?.message}>
                      <Input placeholder="https://company.vn" {...register('website')} />
                    </FormField>
                  </div>
                  <FormField label="Địa chỉ trụ sở / nơi thực tập" error={errors.address?.message} required>
                    <Input placeholder="Số nhà, đường, quận/huyện, tỉnh/thành phố" {...register('address')} />
                  </FormField>
                </>
              )}

              {step === 2 && (
                <FileUploadDropzone
                  category="COMPANY_FORM"
                  label="Giấy tiếp nhận thực tập / Thư mời (có dấu hoặc xác nhận)"
                  files={evidenceFiles}
                  onChange={setEvidenceFiles}
                />
              )}

              {step === 3 && (
                <>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <FormField label="Người hướng dẫn tại DN" error={errors.contact_name?.message} required>
                      <Input placeholder="Họ tên mentor / HR" {...register('contact_name')} />
                    </FormField>
                    <FormField label="Chức vụ" error={errors.contact_position?.message}>
                      <Input placeholder="Tech Lead / HRBP" {...register('contact_position')} />
                    </FormField>
                    <FormField label="Email liên hệ" error={errors.contact_email?.message} required>
                      <Input type="email" placeholder="mentor@company.vn" {...register('contact_email')} />
                    </FormField>
                    <FormField label="Số điện thoại" error={errors.contact_phone?.message} required>
                      <Input placeholder="09xxxxxxxx" {...register('contact_phone')} />
                    </FormField>
                    <FormField label="Vị trí thực tập" error={errors.position_name?.message} required>
                      <Input placeholder="Backend Intern..." {...register('position_name')} />
                    </FormField>
                    <FormField label="Hình thức làm việc">
                      <Select {...register('work_mode')}>
                        <option value="ONSITE">Tại văn phòng</option>
                        <option value="HYBRID">Linh hoạt</option>
                        <option value="REMOTE">Từ xa</option>
                      </Select>
                    </FormField>
                    <FormField label="Ngày bắt đầu" error={errors.start_date?.message} required>
                      <Input type="date" {...register('start_date')} />
                    </FormField>
                    <FormField label="Ngày kết thúc" error={errors.end_date?.message} required>
                      <Input type="date" {...register('end_date')} />
                    </FormField>
                  </div>
                  <FormField label="Mô tả công việc dự kiến" error={errors.job_description?.message} required>
                    <Textarea rows={3} placeholder="Mô tả nội dung chuyên môn sẽ tham gia..." {...register('job_description')} />
                  </FormField>
                  <label className="flex items-start gap-2 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs cursor-pointer">
                    <input
                      type="checkbox"
                      {...register('privacy_consent')}
                      className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                    />
                    <span>
                      Tôi cam kết thông tin doanh nghiệp và giấy tiếp nhận là chính xác, cho phép Khoa xử lý hồ sơ và liên hệ người phụ trách để xác minh nơi thực tập. Thông báo quyền riêng tư: external-placement-v1.
                    </span>
                  </label>
                  {errors.privacy_consent && (
                    <p className="text-xs text-rose-600">{errors.privacy_consent.message}</p>
                  )}
                </>
              )}

              <div className="flex items-center justify-between pt-2">
                {step > 1 ? (
                  <Button variant="outline" onClick={() => setStep((s) => (s === 3 ? 2 : 1))}>
                    Quay lại
                  </Button>
                ) : (
                  <div />
                )}
                {step < 3 ? (
                  <Button onClick={() => void handleNext()}>Tiếp tục</Button>
                ) : (
                  <Button type="submit" disabled={!enrollmentId || evidenceFiles.length === 0} loading={createMutation.isPending}>
                    Gửi Khoa thẩm định
                  </Button>
                )}
              </div>
            </form>
          </CardContent>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader>
            <h2 className="text-sm font-semibold">Hồ sơ đã gửi ({response?.meta?.total ?? 0})</h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {listError && <p role="alert">{extractApiErrorMessage(listError)}</p>}
            {listPending ? <p>Đang tải hồ sơ...</p> : !listError && requests.length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có hồ sơ DN tự tìm nào.</p>
            ) : (
              requests.map((r) => (
                <div
                  key={r.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-1.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold text-slate-900 dark:text-slate-100">
                      {r.company_name}
                    </p>
                    <StatusBadge status={r.status} />
                  </div>
                  <p className="text-slate-500">
                    {r.offering_name} ·{' '}
                    Vị trí: {r.position_name} · {formatDateVN(r.start_date)} – {formatDateVN(r.end_date)}
                  </p>
                  <FilePreview fileId={r.evidence_file_id} fileName={r.evidence_file_name} mimeType={r.evidence_mime_type} sizeBytes={r.evidence_size_bytes} />
                  {r.status === 'CHANGES_REQUESTED' && <Button variant="outline" size="sm" onClick={() => {
                    setReplacesId(r.id); setEnrollmentId(r.enrollment_id); setEvidenceFiles([]); setStep(1);
                    reset({ company_name: r.company_name, tax_code: r.tax_code ?? '', website: r.website ?? '', address: r.address, contact_name: r.contact_name, contact_position: r.contact_position ?? '', contact_email: r.contact_email, contact_phone: r.contact_phone, position_name: r.position_name, work_mode: r.work_mode, job_description: r.job_description, start_date: r.start_date, end_date: r.end_date, privacy_consent: false });
                  }}>Bổ sung bằng hồ sơ mới</Button>}
                  {r.decision_reason && (
                    <p className="rounded bg-slate-50 dark:bg-slate-950/60 p-2 text-slate-600 dark:text-slate-300">
                      Phản hồi Khoa: {r.decision_reason}
                    </p>
                  )}
                </div>
              ))
            )}
            <div className="flex justify-between gap-2">
              <Button variant="outline" size="sm" disabled={page === 1 || listPending} onClick={() => setPage(page - 1)}>Trang trước</Button>
              <Button variant="outline" size="sm" disabled={page * 10 >= (response?.meta?.total ?? 0) || listPending} onClick={() => setPage(page + 1)}>Trang sau</Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
