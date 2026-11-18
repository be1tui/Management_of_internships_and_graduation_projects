import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { UserCheck } from 'lucide-react';
import { thesesApi } from '../../features/theses/api';
import { useToast } from '../../hooks/use-toast';
import type { ThesisAssignment } from '../../types';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { EntityDrawer } from '../../components/common/EntityDrawer';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Button } from '../../components/ui/button';
import { FormField, Select } from '../../components/ui/input';

export function FacultyAdvisorsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ThesisAssignment | null>(null);
  const [nextAdvisorId, setNextAdvisorId] = useState('');
  const [nextReviewerId, setNextReviewerId] = useState('');

  const { data: assignments = [] } = useQuery({
    queryKey: ['thesis-assignments', 'faculty'],
    queryFn: () => thesesApi.listAssignments('faculty'),
  });

  const { data: advisors = [] } = useQuery({
    queryKey: ['thesis-advisors'],
    queryFn: () => thesesApi.listAdvisors(),
  });

  const { data: reviewerAssignments = [] } = useQuery({
    queryKey: ['reviewer-assignments', 'faculty'],
    queryFn: () => thesesApi.listReviewerAssignments('faculty'),
  });

  const reassignMutation = useMutation({
    mutationFn: () => thesesApi.reassignAdvisor(selected!.id, nextAdvisorId),
    onSuccess: () => {
      toast({ title: 'Đã cập nhật Giảng viên hướng dẫn', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['thesis-assignments'] });
    },
  });

  const assignReviewerMutation = useMutation({
    mutationFn: () => thesesApi.assignReviewer(selected!.id, nextReviewerId),
    onSuccess: () => {
      toast({ title: 'Đã phân công Giảng viên phản biện độc lập', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['reviewer-assignments'] });
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || 'Không thể phân công phản biện.';
      toast({ title: 'Lỗi phân công phản biện', description: msg, variant: 'error' });
    },
  });

  const columns: DataColumn<ThesisAssignment>[] = [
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
      key: 'topic_title',
      header: 'Đề tài ĐATN',
      render: (r) => <span className="text-xs font-medium">{r.topic_title}</span>,
    },
    {
      key: 'advisor_name',
      header: 'GVHD',
      render: (r) => <span className="text-xs font-medium">{r.advisor_name}</span>,
    },
    {
      key: 'reviewer',
      header: 'GVPB độc lập',
      render: (r) => {
        const rev = reviewerAssignments.find((x) => x.assignment_id === r.id);
        return rev ? (
          <div className="flex items-center gap-1.5 text-xs">
            <span>{rev.reviewer_name}</span>
            <StatusBadge status={rev.status} />
          </div>
        ) : (
          <span className="text-xs text-slate-400">Chưa phân công</span>
        );
      },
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
            setNextAdvisorId(r.advisor_id);
            const nonAdvisor = advisors.find((a) => a.user_id !== r.advisor_id);
            setNextReviewerId(nonAdvisor?.user_id ?? '');
          }}
        >
          <UserCheck className="h-3.5 w-3.5" />
          Phân công
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Phân công Giảng viên hướng dẫn & Phản biện"
        description="Theo dõi hạn mức hướng dẫn của giảng viên và phân công Giảng viên phản biện (khác GVHD)."
      />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {advisors.map((a) => (
          <div
            key={a.user_id}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs space-y-1"
          >
            <p className="font-semibold text-sm text-slate-900 dark:text-slate-100">
              {a.title} {a.full_name}
            </p>
            <p className="text-slate-500">{a.expertise}</p>
            <p className="font-medium text-indigo-600 dark:text-indigo-400 tabular-nums">
              Đang hướng dẫn: {a.current_supervisions ?? 0} / {a.max_supervisions ?? 10} SV
            </p>
          </div>
        ))}
      </div>

      <DataTable
        data={assignments}
        columns={columns}
        rowKey={(r) => r.id}
        searchPlaceholder="Tìm sinh viên, đề tài, giảng viên..."
      />

      <EntityDrawer
        open={Boolean(selected)}
        onOpenChange={(o) => !o && setSelected(null)}
        title={`Phân công GV: ${selected?.student_name ?? ''}`}
        subtitle={selected?.topic_title}
      >
        {selected && (
          <div className="space-y-6">
            <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
              <h3 className="text-sm font-semibold">1. Đổi / Phân công Giảng viên hướng dẫn</h3>
              <FormField label="Chọn GVHD">
                <Select value={nextAdvisorId} onChange={(e) => setNextAdvisorId(e.target.value)}>
                  {advisors.map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.title} {a.full_name} ({a.current_supervisions}/{a.max_supervisions})
                    </option>
                  ))}
                </Select>
              </FormField>
              <Button
                size="sm"
                loading={reassignMutation.isPending}
                onClick={() => reassignMutation.mutate()}
              >
                Cập nhật GVHD
              </Button>
            </div>

            <div className="space-y-3 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
              <h3 className="text-sm font-semibold">2. Phân công Giảng viên phản biện độc lập</h3>
              <p className="text-xs text-slate-500">
                Quy tắc: Giảng viên phản biện không được trùng với Giảng viên hướng dẫn ({selected.advisor_name}).
              </p>
              <FormField label="Chọn Giảng viên phản biện">
                <Select value={nextReviewerId} onChange={(e) => setNextReviewerId(e.target.value)}>
                  {advisors
                    .filter((a) => a.user_id !== selected.advisor_id)
                    .map((a) => (
                      <option key={a.user_id} value={a.user_id}>
                        {a.title} {a.full_name}
                      </option>
                    ))}
                </Select>
              </FormField>
              <Button
                size="sm"
                disabled={!nextReviewerId}
                loading={assignReviewerMutation.isPending}
                onClick={() => assignReviewerMutation.mutate()}
              >
                Phân công GVPB
              </Button>
            </div>
          </div>
        )}
      </EntityDrawer>
    </div>
  );
}
