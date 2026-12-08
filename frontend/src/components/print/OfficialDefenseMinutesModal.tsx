import React from 'react';
import { useQuery } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import { Download, Printer, X } from 'lucide-react';
import { defensesApi, type OfficialMinutesData } from '../../features/defenses/api';
import { formatDateTimeVN, formatScore } from '../../lib/format';
import { Button } from '../ui/button';

interface OfficialDefenseMinutesModalProps {
  scheduleId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const ROLE_LABELS: Record<string, string> = {
  CHAIR: 'Chủ tịch HĐ',
  SECRETARY: 'Thư ký HĐ',
  REVIEWER: 'Ủy viên - Phản biện',
  MEMBER: 'Ủy viên',
};

function buildPrintableMinutesHtml(m: OfficialMinutesData): string {
  const memberRows = m.members
    .map((mem, idx) => {
      const sc = m.scores.find((s) => s.member_id === mem.id);
      return `<tr>
        <td style="text-align:center">${idx + 1}</td>
        <td>${mem.full_name} (${mem.staff_code})</td>
        <td>${ROLE_LABELS[mem.role] ?? mem.role}</td>
        <td style="text-align:right;font-weight:600">${sc?.final_score != null ? sc.final_score.toFixed(2) : '—'}</td>
        <td>${sc?.notes ?? ''}</td>
      </tr>`;
    })
    .join('');

  return `<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<title>Biên bản chấm ĐATN Mẫu 17 - ${m.student.student_code}</title>
<style>
  @page { size: A4; margin: 18mm; }
  body { font-family: "Times New Roman", serif; font-size: 13pt; line-height: 1.45; color: #111; max-width: 780px; margin: 0 auto; }
  .header { display: flex; justify-content: space-between; text-align: center; margin-bottom: 16px; }
  .header .col { width: 48%; }
  .title { text-align: center; font-weight: bold; font-size: 15pt; margin: 12px 0 4px; }
  .subtitle { text-align: center; font-style: italic; margin-bottom: 14px; }
  table { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 12pt; }
  th, td { border: 1px solid #333; padding: 6px 8px; vertical-align: top; }
  th { background: #f3f4f6; }
  .sign-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 28px; text-align: center; font-size: 11.5pt; }
  .sign-box { min-height: 95px; }
</style>
</head>
<body>
  <div class="header">
    <div class="col">
      <div><strong>${m.institution_name}</strong></div>
      <div>${m.faculty_name}</div>
    </div>
    <div class="col">
      <div><strong>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</strong></div>
      <div>Độc lập - Tự do - Hạnh phúc</div>
    </div>
  </div>
  <div class="title">BIÊN BẢN CHẤM ĐỒ ÁN TỐT NGHIỆP (MẪU 17)</div>
  <div class="subtitle">${m.course_name} · ${m.offering_name} (Năm học ${m.academic_year}, HK ${m.semester})</div>
  <p><strong>1. Sinh viên thực hiện:</strong> ${m.student.full_name} — Mã SV: ${m.student.student_code} — Lớp: ${m.student.class_code}</p>
  <p><strong>2. Tên đề tài:</strong> ${m.topic_title}</p>
  <p><strong>3. Hội đồng bảo vệ:</strong> ${m.panel_name} · Phòng: ${m.room} (${m.location}) · Thời gian: ${formatDateTimeVN(m.start_at)}</p>
  <p><strong>4. Cán bộ hướng dẫn &amp; phản biện:</strong><br/>
     • GVHD (A1.2): ${m.advisor.full_name} (${m.advisor.staff_code}) — Điểm: <strong>${m.advisor.score != null ? m.advisor.score.toFixed(2) : '—'}</strong><br/>
     • GVPB (A2.1): ${m.reviewer ? `${m.reviewer.full_name} (${m.reviewer.staff_code}) — Điểm: <strong>${m.reviewer.score != null ? m.reviewer.score.toFixed(2) : '—'}</strong>` : 'Không yêu cầu / Chưa phân công'}
  </p>
  <p><strong>5. Điểm đánh giá của các thành viên Hội đồng (A2.2):</strong></p>
  <table>
    <thead><tr><th style="width:42px">STT</th><th>Họ và tên</th><th>Vai trò</th><th style="width:76px">Điểm</th><th>Nhận xét</th></tr></thead>
    <tbody>${memberRows}</tbody>
  </table>
  <p><strong>Điểm trung bình Hội đồng:</strong> ${m.average_score != null ? m.average_score.toFixed(2) : '—'} (<em>Bằng chữ: ${m.average_score_words}</em>)</p>
  <p><strong>6. Kết luận &amp; Nội dung biên bản:</strong> [${m.minutes?.conclusion ?? 'CHƯA CHỐT'}] ${m.minutes?.notes ?? ''}</p>
  <div class="sign-grid">
    ${m.signatures.map((s) => `<div class="sign-box"><strong>${s.title}</strong><br/><span style="font-size:10.5pt">(Ký, ghi rõ họ tên)</span></div>`).join('')}
  </div>
</body>
</html>`;
}

export function OfficialDefenseMinutesModal({
  scheduleId,
  open,
  onOpenChange,
}: OfficialDefenseMinutesModalProps) {
  const { data, isLoading } = useQuery({
    queryKey: ['official-minutes', scheduleId],
    queryFn: () => defensesApi.getOfficialMinutes(scheduleId!),
    enabled: Boolean(open && scheduleId),
  });

  const handlePrint = () => {
    if (!data) return;
    const html = buildPrintableMinutesHtml(data);
    const win = window.open('', '_blank', 'noopener,noreferrer,width=900,height=750');
    if (!win) return;
    win.document.write(html);
    win.document.close();
    win.focus();
    win.print();
  };

  const handleDownloadHtml = () => {
    if (!data) return;
    const blob = new Blob([buildPrintableMinutesHtml(data)], { type: 'text/html;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `bien-ban-mau-17-${data.student.student_code}.html`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[94vw] max-w-3xl max-h-[88vh] overflow-y-auto -translate-x-1/2 -translate-y-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-xl">
          <div className="flex items-start justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-3">
            <div>
              <Dialog.Title className="text-base font-semibold">
                Biên bản chấm Đồ án tốt nghiệp chính thức (Mẫu 17 — ĐH Vinh)
              </Dialog.Title>
              <Dialog.Description className="text-xs text-slate-500">
                Xem trước khổ A4, in trực tiếp hoặc tải tệp HTML lưu trữ.
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <button type="button" className="rounded p-1 text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          {isLoading || !data ? (
            <div className="py-10 text-center text-sm text-slate-500">Đang tải dữ liệu biên bản...</div>
          ) : (
            <div className="mt-4 space-y-4 text-xs">
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 p-4 space-y-1.5">
                <p className="text-center font-bold text-sm">
                  {data.institution_name} · {data.faculty_name}
                </p>
                <p className="text-center text-slate-500">
                  {data.offering_name} (Năm học {data.academic_year}, HK {data.semester})
                </p>
                <p>
                  <strong>Sinh viên:</strong> {data.student.full_name} ({data.student.student_code}) · Lớp{' '}
                  {data.student.class_code}
                </p>
                <p>
                  <strong>Đề tài:</strong> {data.topic_title}
                </p>
                <p>
                  <strong>Hội đồng:</strong> {data.panel_name} · Phòng {data.room} ({data.location}) ·{' '}
                  {formatDateTimeVN(data.start_at)}
                </p>
                <p>
                  <strong>GVHD (A1.2):</strong> {data.advisor.full_name} ({formatScore(data.advisor.score)}đ) ·{' '}
                  <strong>GVPB (A2.1):</strong>{' '}
                  {data.reviewer
                    ? `${data.reviewer.full_name} (${formatScore(data.reviewer.score)}đ)`
                    : 'Không yêu cầu'}
                </p>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse border border-slate-200 dark:border-slate-800">
                  <thead>
                    <tr className="bg-slate-100 dark:bg-slate-800/70 text-left">
                      <th className="border border-slate-200 dark:border-slate-700 p-2">Thành viên HĐ</th>
                      <th className="border border-slate-200 dark:border-slate-700 p-2">Vai trò</th>
                      <th className="border border-slate-200 dark:border-slate-700 p-2 text-right">Điểm A2.2</th>
                      <th className="border border-slate-200 dark:border-slate-700 p-2">Nhận xét</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.members.map((m) => {
                      const sc = data.scores.find((s) => s.member_id === m.id);
                      return (
                        <tr key={m.id}>
                          <td className="border border-slate-200 dark:border-slate-800 p-2">
                            {m.full_name} ({m.staff_code})
                          </td>
                          <td className="border border-slate-200 dark:border-slate-800 p-2">
                            {ROLE_LABELS[m.role] ?? m.role}
                          </td>
                          <td className="border border-slate-200 dark:border-slate-800 p-2 text-right font-semibold tabular-nums">
                            {sc?.final_score != null ? sc.final_score.toFixed(2) : '—'}
                          </td>
                          <td className="border border-slate-200 dark:border-slate-800 p-2">
                            {sc?.notes ?? '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="rounded-lg border border-indigo-200 dark:border-indigo-900 bg-indigo-50/60 dark:bg-indigo-950/30 p-3 space-y-1">
                <p>
                  <strong>Điểm trung bình Hội đồng:</strong>{' '}
                  <span className="text-sm font-bold text-indigo-700 dark:text-indigo-300 tabular-nums">
                    {data.average_score != null ? data.average_score.toFixed(2) : '—'}
                  </span>{' '}
                  · Bằng chữ: <em>{data.average_score_words}</em>
                </p>
                <p>
                  <strong>Kết luận biên bản:</strong> {data.minutes?.conclusion ?? 'Chưa lập biên bản'} —{' '}
                  {data.minutes?.notes ?? ''}
                </p>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 text-center">
                {data.signatures.map((sig) => (
                  <div
                    key={sig.role}
                    className="rounded border border-dashed border-slate-300 dark:border-slate-700 p-3 min-h-[72px]"
                  >
                    <p className="font-semibold text-[11px]">{sig.title}</p>
                    <p className="mt-4 text-[10px] text-slate-400">(Ký, ghi rõ họ tên)</p>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap justify-end gap-2 pt-3 border-t border-slate-200 dark:border-slate-800">
                <Button variant="outline" size="sm" onClick={handleDownloadHtml}>
                  <Download className="h-3.5 w-3.5" />
                  Tải HTML Mẫu 17
                </Button>
                <Button size="sm" onClick={handlePrint}>
                  <Printer className="h-3.5 w-3.5" />
                  In Biên bản A4
                </Button>
              </div>
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
