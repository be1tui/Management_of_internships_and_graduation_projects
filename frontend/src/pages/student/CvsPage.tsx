import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Lock } from 'lucide-react';
import { extractApiErrorMessage } from '../../lib/api-client';
import { internshipsApi } from '../../features/internships/api';
import { formatDateTimeVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { FileUploadDropzone, type UploadedFileItem } from '../../components/files/FileUploadDropzone';
import { FilePreview } from '../../components/files/FilePreview';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';

export function CvsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [uploaded, setUploaded] = useState<UploadedFileItem[]>([]);

  const { data: cvs = [], error: listError, isPending } = useQuery({
    queryKey: ['student-cvs'],
    queryFn: () => internshipsApi.listCVs(),
  });

  const saveCvMutation = useMutation({
    mutationFn: () =>
      internshipsApi.uploadCV({
        file_id: uploaded[0].file_id,
      }),
    onSuccess: () => {
      setUploaded([]);
      toast({ title: 'Đã lưu phiên bản CV mới', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['student-cvs'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Quản lý CV cá nhân"
        description="Hỗ trợ đa phiên bản CV. Doanh nghiệp chỉ xem được CV khi bạn chủ động ứng tuyển vào tin tuyển dụng."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-1">
          <CardHeader>
            <h2 className="text-sm font-semibold">Tải lên phiên bản CV mới</h2>
          </CardHeader>
          <CardContent className="space-y-4">
            <FileUploadDropzone
              category="CV"
              label="Tệp CV (PDF hoặc DOCX)"
              files={uploaded}
              onChange={setUploaded}
            />
            <p className="text-xs text-slate-500">Chọn phiên bản CV cụ thể khi ứng tuyển.</p>
            <Button
              className="w-full"
              disabled={uploaded.length === 0}
              loading={saveCvMutation.isPending}
              onClick={() => saveCvMutation.mutate()}
            >
              Lưu vào danh sách CV
            </Button>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <h2 className="text-sm font-semibold">Danh sách CV ({cvs.length})</h2>
            <span className="inline-flex items-center gap-1 text-xs text-slate-500">
              <Lock className="h-3.5 w-3.5" />
              Riêng tư theo từng đơn ứng tuyển
            </span>
          </CardHeader>
          <CardContent className="space-y-3">
            {isPending && <p>Đang tải danh sách CV...</p>}
            {listError && <p role="alert">{extractApiErrorMessage(listError)}</p>}
            {!isPending && !listError && cvs.length === 0 && <p>Chưa có phiên bản CV đã lưu.</p>}
            {cvs.map((cv) => (
              <div
                key={cv.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs">
                    <span className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 font-semibold tabular-nums">
                      v{cv.version}
                    </span>
                    <span className="text-slate-500 tabular-nums">
                      Tải lên: {formatDateTimeVN(cv.created_at)}
                    </span>
                  </div>
                </div>
                <FilePreview fileId={cv.file_id} fileName={cv.file_name} sizeBytes={cv.size_bytes} mimeType={cv.mime_type} subtitle={`Trạng thái: ${cv.file_status}`} />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
