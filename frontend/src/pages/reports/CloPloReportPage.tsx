import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Award, CheckCircle2, Download, FileSpreadsheet } from 'lucide-react';
import { defensesApi } from '../../features/defenses/api';
import { reportsApi } from '../../features/reports/api';
import { formatScore } from '../../lib/format';
import { useToast } from '../../hooks/use-toast';
import { extractApiErrorMessage } from '../../lib/api-client';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { Select } from '../../components/ui/input';

export function CloPloReportPage() {
  const { toast } = useToast();
  const [offeringId, setOfferingId] = useState('');
  const [downloading, setDownloading] = useState(false);

  const { data: offerings = [] } = useQuery({
    queryKey: ['defense-offerings'],
    queryFn: () => defensesApi.listOfferings(),
  });

  const { data: report, isLoading } = useQuery({
    queryKey: ['clo-plo-report', offeringId],
    queryFn: () => reportsApi.getCloPloReport(offeringId || undefined),
  });

  const handleDownloadCsv = async () => {
    try {
      setDownloading(true);
      await reportsApi.downloadCloPloCsv(offeringId || undefined);
    } catch (err) {
      toast({ title: extractApiErrorMessage(err), variant: 'error' });
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Báo cáo Chuẩn đầu ra CLO & PLO (SWE30021)"
        description="Tổng hợp mức độ đạt từng CLO (A1.1, A1.2, A2.1, A2.2) và quy chiếu Chuẩn đầu ra Chương trình đào tạo (PLO) phục vụ kiểm định."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="min-w-[220px]">
              <Select value={offeringId} onChange={(e) => setOfferingId(e.target.value)}>
                <option value="">Tất cả đợt học phần</option>
                {offerings.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </Select>
            </div>
            <Button size="sm" loading={downloading} onClick={handleDownloadCsv}>
              <Download className="h-3.5 w-3.5" />
              Xuất CSV (UTF-8 BOM)
            </Button>
          </div>
        }
      />

      {isLoading || !report ? (
        <div className="h-48 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
      ) : (
        <>
          {/* PLO Summary */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            {report.plo_summary.map((p) => (
              <Card key={p.plo}>
                <CardContent className="p-4">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span className="font-semibold text-indigo-600 dark:text-indigo-400">{p.plo}</span>
                    <Award className="h-4 w-4 text-indigo-500" />
                  </div>
                  <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100 tabular-nums">
                    {p.avg_attainment_pct.toFixed(1)}%
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Đạt ≥50%: {p.achieved_count}/{p.sample_count} lượt
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>

          {/* CLO Breakdown */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                <h2 className="text-sm font-semibold">Thống kê đạt từng Chuẩn đầu ra (CLO)</h2>
              </div>
              <span className="text-xs text-slate-500">
                Tổng SV có bảng điểm: <strong>{report.total_students}</strong>
              </span>
            </CardHeader>
            <CardContent className="overflow-x-auto text-xs">
              {report.clo_summary.length === 0 ? (
                <p className="text-slate-500">
                  Chưa có dữ liệu CLO. Hãy tính lại bảng điểm sau khi chấm các phiếu rubric có gắn mã CLO.
                </p>
              ) : (
                <table className="w-full border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-slate-800 text-left text-slate-500">
                      <th className="py-2 pr-3">Mã CLO</th>
                      <th className="py-2 pr-3">Ánh xạ PLO</th>
                      <th className="py-2 pr-3">Mô tả chuẩn đầu ra</th>
                      <th className="py-2 pr-3 text-right">Đạt TB (%)</th>
                      <th className="py-2 text-right">Tỷ lệ SV đạt (≥50%)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.clo_summary.map((c) => (
                      <tr key={c.clo} className="border-b border-slate-100 dark:border-slate-800/60">
                        <td className="py-2 pr-3 font-semibold">{c.clo}</td>
                        <td className="py-2 pr-3">
                          <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] font-medium text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
                            {c.plo}
                          </span>
                        </td>
                        <td className="py-2 pr-3 text-slate-600 dark:text-slate-300">{c.label}</td>
                        <td className="py-2 pr-3 text-right font-semibold tabular-nums">
                          {c.avg_attainment_pct.toFixed(1)}%
                        </td>
                        <td className="py-2 text-right tabular-nums">
                          {c.achieved_count}/{c.student_count}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          {/* Student List */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <FileSpreadsheet className="h-4 w-4 text-indigo-600" />
                <h2 className="text-sm font-semibold">
                  Chi tiết CLO theo Sinh viên ({report.students.length})
                </h2>
              </div>
            </CardHeader>
            <CardContent className="overflow-x-auto text-xs">
              <table className="w-full border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-left text-slate-500">
                    <th className="py-2 pr-3">Mã SV</th>
                    <th className="py-2 pr-3">Họ và tên</th>
                    <th className="py-2 pr-3">Lớp</th>
                    <th className="py-2 pr-3 text-right">Điểm HP</th>
                    <th className="py-2 pr-3">Điểm chữ</th>
                    <th className="py-2 pr-3 text-right">Đạt CLO (%)</th>
                    <th className="py-2">Trạng thái</th>
                  </tr>
                </thead>
                <tbody>
                  {report.students.map((s) => (
                    <tr
                      key={`${s.offering_id}-${s.student_code}`}
                      className="border-b border-slate-100 dark:border-slate-800/60"
                    >
                      <td className="py-2 pr-3 font-medium">{s.student_code}</td>
                      <td className="py-2 pr-3">{s.student_name}</td>
                      <td className="py-2 pr-3">{s.class_code}</td>
                      <td className="py-2 pr-3 text-right font-semibold tabular-nums">
                        {formatScore(s.final_display_score)}
                      </td>
                      <td className="py-2 pr-3 font-semibold">{s.letter_grade ?? '—'}</td>
                      <td className="py-2 pr-3 text-right tabular-nums">
                        {s.overall_attainment_pct.toFixed(1)}%
                      </td>
                      <td className="py-2">
                        <StatusBadge status={s.grade_status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
