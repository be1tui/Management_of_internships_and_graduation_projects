import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { CalendarDays, MapPin, Users } from 'lucide-react';
import { defensesApi } from '../../features/defenses/api';
import { PanelSimilarity } from '../../features/similarity/RoleSimilarity';
import { formatDateTimeVN } from '../../lib/format';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent } from '../../components/ui/card';

export function CouncilSchedulesPage() {
  const { data: schedules = [] } = useQuery({
    queryKey: ['defense-schedules', 'council'],
    queryFn: () => defensesApi.listSchedules('council'),
  });
  const { data: panels = [] } = useQuery({
    queryKey: ['defense-panels'],
    queryFn: () => defensesApi.listPanels(),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Lịch bảo vệ của Hội đồng"
        description="Danh sách các phiên bảo vệ được phân công chấm điểm và lập biên bản."
      />

      <div className="space-y-3">
        {schedules.map((s) => {
          const panel = panels.find((p) => p.id === s.panel_id);
          const submittedCount = s.scores.length;
          const totalRequired = panel?.members.filter((m) => m.required_flag).length ?? 3;
          return (
            <Card key={s.id}>
              <CardContent className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold">
                      {s.student_name} ({s.student_code})
                    </h3>
                    <StatusBadge status={s.status} />
                  </div>
                  <p className="text-sm text-slate-700 dark:text-slate-200">{s.topic_title}</p>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <CalendarDays className="h-3.5 w-3.5" />
                      {formatDateTimeVN(s.start_at)} – {formatDateTimeVN(s.end_at)}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-3.5 w-3.5" />
                      {s.room} · {s.panel_name}
                    </span>
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <Users className="h-3.5 w-3.5" />
                      Đã chấm: {submittedCount}/{totalRequired} thành viên bắt buộc
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <PanelSimilarity scheduleId={s.id} />
                  <Link to="/council/scoring">
                    <Button size="sm">Chấm điểm Rubric</Button>
                  </Link>
                  <Link to="/council/minutes">
                    <Button size="sm" variant="outline">
                      Biên bản
                    </Button>
                  </Link>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
