import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Building2, CheckCircle2, MapPin, Search, Users } from 'lucide-react';
import { internshipsApi } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { InternshipPosting } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { EmptyState } from '../../components/common/EmptyState';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Select, Textarea } from '../../components/ui/input';

const WORK_MODE_LABEL: Record<string, string> = {
  ONSITE: 'Tại văn phòng',
  HYBRID: 'Linh hoạt (Hybrid)',
  REMOTE: 'Từ xa',
};

export function OpportunitiesPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [workMode, setWorkMode] = useState('');
  const [selected, setSelected] = useState<InternshipPosting | null>(null);
  const [cvId, setCvId] = useState('');
  const [coverLetter, setCoverLetter] = useState('');
  const [consent, setConsent] = useState(false);
  const [applyError, setApplyError] = useState<string | null>(null);
  const [applySuccess, setApplySuccess] = useState<string | null>(null);

  const { data: postingsRes, isLoading } = useQuery({
    queryKey: ['postings', 'student', search, workMode],
    queryFn: () =>
      internshipsApi.listPostings({
        scope: 'student',
        search: search || undefined,
        work_mode: workMode || undefined,
      }),
  });

  const { data: cvs = [] } = useQuery({
    queryKey: ['student-cvs'],
    queryFn: () => internshipsApi.listCVs(),
  });

  const applyMutation = useMutation({
    mutationFn: () =>
      internshipsApi.applyToPosting(selected!.id, {
        cv_id: cvId || cvs.find((c) => c.is_default)?.id || cvs[0]?.id,
        cover_letter: coverLetter,
        consent_accepted: consent,
      }),
    onSuccess: () => {
      const targetTitle = selected?.title ?? 'vị trí thực tập';
      setApplyError(null);
      setApplySuccess(`Đã gửi đơn ứng tuyển "${targetTitle}" thành công. Bạn có thể theo dõi phản hồi tại mục Đơn ứng tuyển.`);
      toast({
        title: 'Đã nộp đơn ứng tuyển thành công',
        description: 'Theo dõi trạng thái phản hồi từ doanh nghiệp tại mục Đơn ứng tuyển.',
        variant: 'success',
      });
      setSelected(null);
      setCoverLetter('');
      setConsent(false);
      void queryClient.invalidateQueries({ queryKey: ['applications'] });
      void queryClient.invalidateQueries({ queryKey: ['postings'] });
    },
    onError: (err: unknown) => {
      const msg = extractApiErrorMessage(err) || 'Không thể nộp đơn ứng tuyển.';
      setApplyError(msg);
      toast({ title: 'Ứng tuyển thất bại', description: msg, variant: 'error' });
    },
  });

  const postings = postingsRes?.data ?? [];
  const effectiveCvId = cvId || cvs.find((c) => c.is_default)?.id || cvs[0]?.id || '';

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cơ hội thực tập tại Doanh nghiệp liên kết"
        description="Các tin tuyển dụng đã được Khoa kiểm duyệt từ đối tác có thỏa thuận hợp tác còn hiệu lực."
      />

      {applySuccess && (
        <div className="flex items-start justify-between gap-3 rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50/80 dark:bg-emerald-950/30 p-3.5 text-xs text-emerald-800 dark:text-emerald-300">
          <div className="flex items-start gap-2">
            <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" />
            <span>{applySuccess}</span>
          </div>
          <button
            type="button"
            className="text-emerald-700 dark:text-emerald-300 hover:underline shrink-0"
            onClick={() => setApplySuccess(null)}
          >
            Đóng
          </button>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm theo vị trí, doanh nghiệp, kỹ năng..."
            className="h-10 w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 pl-9 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
          />
        </div>
        <Select
          value={workMode}
          onChange={(e) => setWorkMode(e.target.value)}
          className="w-48"
          aria-label="Lọc hình thức làm việc"
        >
          <option value="">Tất cả hình thức</option>
          <option value="ONSITE">Tại văn phòng</option>
          <option value="HYBRID">Linh hoạt (Hybrid)</option>
          <option value="REMOTE">Từ xa</option>
        </Select>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[1, 2].map((i) => (
            <div key={i} className="h-44 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      ) : postings.length === 0 ? (
        <EmptyState
          title="Chưa có tin tuyển phù hợp"
          description="Thử xóa bộ lọc tìm kiếm hoặc nộp hồ sơ Doanh nghiệp tự tìm nếu bạn đã có nơi tiếp nhận."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {postings.map((p) => (
            <Card key={p.id} className="hover:border-indigo-300 dark:hover:border-indigo-700 transition-colors">
              <CardContent className="p-5 flex flex-col justify-between h-full gap-4">
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-indigo-600 dark:text-indigo-400 flex items-center gap-1.5">
                        <Building2 className="h-3.5 w-3.5 shrink-0" />
                        <span className="truncate">{p.enterprise_name}</span>
                      </p>
                      <h3 className="mt-1 text-base font-semibold text-slate-900 dark:text-slate-100">
                        {p.title}
                      </h3>
                    </div>
                    <StatusBadge status={p.status} />
                  </div>

                  <p className="text-xs text-slate-600 dark:text-slate-300 line-clamp-2 leading-relaxed">
                    {p.description}
                  </p>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-3.5 w-3.5" />
                      {p.location} · {WORK_MODE_LABEL[p.work_mode] ?? p.work_mode}
                    </span>
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <Users className="h-3.5 w-3.5" />
                      Còn {p.remaining_quota}/{p.quota} chỉ tiêu
                    </span>
                  </div>

                  <p className="text-xs font-medium text-emerald-700 dark:text-emerald-400">
                    Trợ cấp thực tập: {p.allowance || 'Thỏa thuận'}
                  </p>

                  {p.skills.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {p.skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-700 dark:text-slate-300"
                        >
                          {skill}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-between border-t border-slate-100 dark:border-slate-800 pt-3">
                  <span className="text-xs text-slate-500 tabular-nums">
                    Hạn nộp: {formatDateVN(p.due_at)}
                  </span>
                  <Button
                    size="sm"
                    onClick={() => {
                      setApplyError(null);
                      setApplySuccess(null);
                      setSelected(p);
                    }}
                  >
                    Xem & Ứng tuyển
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => {
          if (!o) {
            setSelected(null);
            setApplyError(null);
          }
        }}
        title={selected?.title ?? ''}
        subtitle={selected ? `${selected.enterprise_name} · ${selected.location}` : ''}
        footer={
          selected && (
            <>
              <Button
                variant="outline"
                onClick={() => {
                  setSelected(null);
                  setApplyError(null);
                }}
              >
                Đóng
              </Button>
              <Button
                disabled={!effectiveCvId || !consent}
                loading={applyMutation.isPending}
                onClick={() => {
                  setApplyError(null);
                  applyMutation.mutate();
                }}
              >
                Gửi đơn ứng tuyển
              </Button>
            </>
          )
        }
      >
        {selected && (
          <div className="space-y-5">
            {applyError && (
              <div className="flex items-start gap-2 rounded-lg border border-rose-200 dark:border-rose-900 bg-rose-50/80 dark:bg-rose-950/30 p-3 text-xs text-rose-700 dark:text-rose-300">
                <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
                <div>
                  <p className="font-semibold">Gửi đơn ứng tuyển thất bại</p>
                  <p className="mt-0.5">{applyError}</p>
                </div>
              </div>
            )}
            <div className="rounded-lg bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-1.5">
              <p>
                <span className="text-slate-500">Vị trí:</span>{' '}
                <strong>{selected.position_name}</strong>
              </p>
              <p>
                <span className="text-slate-500">Hình thức:</span>{' '}
                {WORK_MODE_LABEL[selected.work_mode]} · Hạn nhận CV: {formatDateVN(selected.due_at)}
              </p>
              <p>
                <span className="text-slate-500">Tiền trợ cấp thực tập:</span>{' '}
                <strong className="text-emerald-700 dark:text-emerald-400">
                  {selected.allowance || 'Thỏa thuận'}
                </strong>
              </p>
              <p>
                <span className="text-slate-500">Người hướng dẫn dự kiến:</span>{' '}
                {selected.supervisor_name || 'Doanh nghiệp phân công'}
              </p>
            </div>

            {selected.skills.length > 0 && (
              <div className="space-y-1.5">
                <h4 className="text-sm font-semibold">Kỹ năng yêu cầu</h4>
                <div className="flex flex-wrap gap-1.5">
                  {selected.skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-md bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-900 px-2 py-0.5 text-xs font-medium text-indigo-700 dark:text-indigo-300"
                    >
                      {skill}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <h4 className="text-sm font-semibold">Mô tả công việc</h4>
              <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
                {selected.description}
              </p>
            </div>

            <div className="space-y-1.5">
              <h4 className="text-sm font-semibold">Yêu cầu ứng viên</h4>
              <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
                {selected.requirements}
              </p>
            </div>

            <div className="border-t border-slate-200 dark:border-slate-800 pt-4 space-y-4">
              <FormField label="Chọn CV nộp cho doanh nghiệp" required>
                {cvs.length === 0 ? (
                  <p className="text-xs text-rose-600">
                    Bạn chưa tải CV lên. Vui lòng tải CV tại mục Quản lý CV trước khi ứng tuyển.
                  </p>
                ) : (
                  <Select value={effectiveCvId} onChange={(e) => setCvId(e.target.value)}>
                    {cvs.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.file_name} (Phiên bản v{c.version}
                        {c.is_default ? ' · Mặc định' : ''})
                      </option>
                    ))}
                  </Select>
                )}
              </FormField>

              <FormField label="Thư giới thiệu ngắn">
                <Textarea
                  value={coverLetter}
                  onChange={(e) => setCoverLetter(e.target.value)}
                  placeholder="Giới thiệu kỹ năng, dự án liên quan và thời gian có thể bắt đầu thực tập..."
                  rows={3}
                />
              </FormField>

              <label className="flex items-start gap-2.5 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs cursor-pointer">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span className="text-slate-700 dark:text-slate-300 leading-relaxed">
                  Tôi đồng ý chia sẻ CV đã chọn và thông tin liên hệ với{' '}
                  <strong>{selected.enterprise_name}</strong> để xét duyệt thực tập (chỉ doanh nghiệp nhận đơn mới xem được CV này).
                </span>
              </label>
            </div>
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
