import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import { Eye, Plus, Send, X } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { internshipsApi } from '../../features/internships/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { formatDateVN } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import type { InternshipPosting } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input, Select, Textarea } from '../../components/ui/input';

export function EnterprisePostingsPage() {
  const { me } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [openCreate, setOpenCreate] = useState(false);
  const [detailTarget, setDetailTarget] = useState<InternshipPosting | null>(null);

  const [title, setTitle] = useState('');
  const [positionName, setPositionName] = useState('');
  const [location, setLocation] = useState('Hà Nội');
  const [workMode, setWorkMode] = useState<'ONSITE' | 'HYBRID' | 'REMOTE'>('HYBRID');
  const [allowance, setAllowance] = useState('');
  const [quota, setQuota] = useState(5);
  const [dueAt, setDueAt] = useState('2026-06-30');
  const [skillsText, setSkillsText] = useState('React, TypeScript, REST API');
  const [description, setDescription] = useState('');
  const [requirements, setRequirements] = useState('');

  const isPartnershipActive = me?.enterprise_profile?.partnership_status === 'ACTIVE';

  const { data: res } = useQuery({
    queryKey: ['postings', 'enterprise'],
    queryFn: () => internshipsApi.listPostings({ scope: 'enterprise' }),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      internshipsApi.createPosting({
        title,
        position_name: positionName || title,
        location,
        work_mode: workMode,
        allowance: allowance.trim() || null,
        quota: Number(quota) || 1,
        due_at: new Date(dueAt).toISOString(),
        skills: skillsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        description,
        requirements,
      }),
    onSuccess: () => {
      toast({
        title: 'Đã tạo bản nháp tin tuyển dụng',
        description: 'Nhấn "Gửi Khoa duyệt" để trình kiểm duyệt công bố.',
        variant: 'success',
      });
      setOpenCreate(false);
      setTitle('');
      setAllowance('');
      setDescription('');
      setRequirements('');
      void queryClient.invalidateQueries({ queryKey: ['postings'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const submitMutation = useMutation({
    mutationFn: (id: string) => internshipsApi.submitPosting(id),
    onSuccess: () => {
      toast({ title: 'Đã gửi tin tuyển tới Khoa kiểm duyệt', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['postings'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  const postings = res?.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tin tuyển dụng thực tập"
        description="Tin mới tạo ở trạng thái Bản nháp (DRAFT) và chỉ hiển thị cho sinh viên sau khi Khoa kiểm duyệt (PUBLISHED)."
        actions={
          <Button disabled={!isPartnershipActive} onClick={() => setOpenCreate(true)}>
            <Plus className="h-4 w-4" />
            Tạo tin tuyển dụng
          </Button>
        }
      />

      <div className="space-y-3">
        {postings.map((p) => (
          <Card key={p.id}>
            <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-1.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-semibold">{p.title}</h3>
                  <StatusBadge status={p.status} />
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300">
                  {p.location} · {p.work_mode} · Trợ cấp: {p.allowance || 'Thỏa thuận'} · Chỉ tiêu còn{' '}
                  {p.remaining_quota}/{p.quota} · Hạn nộp{' '}
                  <span className="tabular-nums">{formatDateVN(p.due_at)}</span>
                </p>
                {p.skills.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-0.5">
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
              <div className="flex shrink-0 items-center gap-2">
                <Button size="sm" variant="outline" onClick={() => setDetailTarget(p)}>
                  <Eye className="h-3.5 w-3.5" />
                  Chi tiết
                </Button>
                {p.status === 'DRAFT' && (
                  <Button
                    size="sm"
                    loading={submitMutation.isPending}
                    onClick={() => submitMutation.mutate(p.id)}
                  >
                    <Send className="h-3.5 w-3.5" />
                    Gửi Khoa duyệt
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Dialog.Root
        open={Boolean(detailTarget)}
        onOpenChange={(o) => !o && setDetailTarget(null)}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 max-h-[88vh] overflow-y-auto w-[92vw] max-w-xl -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <Dialog.Title className="text-base font-semibold">
                  {detailTarget?.title}
                </Dialog.Title>
                <p className="text-xs text-slate-500 mt-0.5">{detailTarget?.position_name}</p>
              </div>
              <div className="flex items-center gap-2">
                {detailTarget && <StatusBadge status={detailTarget.status} />}
                <Dialog.Close asChild>
                  <button type="button" className="rounded p-1 text-slate-400">
                    <X className="h-4 w-4" />
                  </button>
                </Dialog.Close>
              </div>
            </div>

            {detailTarget && (
              <div className="space-y-4 text-xs">
                <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 p-3.5">
                  <div>
                    <p className="text-slate-400">Địa điểm</p>
                    <p className="font-medium mt-0.5">{detailTarget.location || '—'}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">Hình thức làm việc</p>
                    <p className="font-medium mt-0.5">{detailTarget.work_mode}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">Tiền trợ cấp thực tập</p>
                    <p className="font-medium mt-0.5">
                      {detailTarget.allowance || 'Thỏa thuận / Không có'}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Chỉ tiêu</p>
                    <p className="font-medium mt-0.5 tabular-nums">
                      Còn {detailTarget.remaining_quota}/{detailTarget.quota} sinh viên
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Hạn nhận hồ sơ</p>
                    <p className="font-medium mt-0.5 tabular-nums">
                      {formatDateVN(detailTarget.due_at)}
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-400">Ngày tạo</p>
                    <p className="font-medium mt-0.5 tabular-nums">
                      {formatDateVN(detailTarget.created_at)}
                    </p>
                  </div>
                </div>

                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100 mb-1.5">
                    Kỹ năng yêu cầu
                  </p>
                  {detailTarget.skills.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {detailTarget.skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded-md bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-900 px-2 py-0.5 text-xs font-medium text-indigo-700 dark:text-indigo-300"
                        >
                          {skill}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="text-slate-400">Chưa khai báo kỹ năng</p>
                  )}
                </div>

                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100 mb-1">
                    Mô tả công việc
                  </p>
                  <p className="text-sm text-slate-600 dark:text-slate-300 whitespace-pre-line leading-relaxed">
                    {detailTarget.description || '—'}
                  </p>
                </div>

                <div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100 mb-1">
                    Yêu cầu ứng viên
                  </p>
                  <p className="text-sm text-slate-600 dark:text-slate-300 whitespace-pre-line leading-relaxed">
                    {detailTarget.requirements || '—'}
                  </p>
                </div>

                {detailTarget.moderation_note && (
                  <div className="rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50/60 dark:bg-amber-950/30 p-3">
                    <p className="font-semibold text-amber-800 dark:text-amber-300">
                      Phản hồi từ Khoa
                    </p>
                    <p className="mt-0.5 text-amber-700 dark:text-amber-200">
                      {detailTarget.moderation_note}
                    </p>
                  </div>
                )}
              </div>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <Dialog.Root open={openCreate} onOpenChange={setOpenCreate}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 max-h-[88vh] overflow-y-auto w-[92vw] max-w-xl -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <Dialog.Title className="text-base font-semibold">
                Tạo tin tuyển dụng thực tập mới
              </Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 text-slate-400">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <div className="mt-4 space-y-4">
              <FormField label="Tiêu đề tin tuyển" required>
                <Input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="vd: Thực tập sinh Backend Python / FastAPI"
                />
              </FormField>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <FormField label="Vị trí">
                  <Input
                    value={positionName}
                    onChange={(e) => setPositionName(e.target.value)}
                    placeholder="Backend Intern"
                  />
                </FormField>
                <FormField label="Địa điểm">
                  <Input value={location} onChange={(e) => setLocation(e.target.value)} />
                </FormField>
                <FormField label="Hình thức">
                  <Select
                    value={workMode}
                    onChange={(e) => setWorkMode(e.target.value as typeof workMode)}
                  >
                    <option value="ONSITE">Tại văn phòng</option>
                    <option value="HYBRID">Linh hoạt</option>
                    <option value="REMOTE">Từ xa</option>
                  </Select>
                </FormField>
                <FormField label="Số lượng chỉ tiêu">
                  <Input
                    type="number"
                    min={1}
                    max={50}
                    value={quota}
                    onChange={(e) => setQuota(Number(e.target.value))}
                  />
                </FormField>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <FormField label="Hạn nhận hồ sơ">
                  <Input type="date" value={dueAt} onChange={(e) => setDueAt(e.target.value)} />
                </FormField>
                <FormField label="Tiền trợ cấp thực tập">
                  <Input
                    value={allowance}
                    onChange={(e) => setAllowance(e.target.value)}
                    placeholder="vd: 3.000.000 - 5.000.000 VNĐ/tháng"
                  />
                </FormField>
              </div>
              <FormField label="Kỹ năng (phân cách dấu phẩy)">
                <Input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
              </FormField>
              <FormField label="Mô tả công việc" required>
                <Textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </FormField>
              <FormField label="Yêu cầu ứng viên" required>
                <Textarea
                  rows={2}
                  value={requirements}
                  onChange={(e) => setRequirements(e.target.value)}
                />
              </FormField>
              <div className="flex justify-end gap-2">
                <Dialog.Close asChild>
                  <Button variant="outline">Hủy</Button>
                </Dialog.Close>
                <Button
                  disabled={!title.trim() || !description.trim()}
                  loading={createMutation.isPending}
                  onClick={() => createMutation.mutate()}
                >
                  Lưu bản nháp
                </Button>
              </div>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
