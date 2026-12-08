import React from 'react';
import { Printer } from 'lucide-react';
import type { RubricCriterionItem } from '../../types';
import { computeRubricScore } from '../../lib/business-rules';
import { scoreToVietnameseWords } from '../../lib/vietnamese-number';
import { Button } from '../ui/button';

export type SheetCode = 'A1.1' | 'A1.2' | 'A2.1' | 'A2.2';

const SHEET_TITLES: Record<SheetCode, string> = {
  'A1.1': 'PHIẾU ĐÁNH GIÁ THỰC TẬP TỐT NGHIỆP CỦA CƠ SỞ (A1.1)',
  'A1.2': 'PHIẾU ĐÁNH GIÁ CỦA GIẢNG VIÊN HƯỚNG DẪN (A1.2)',
  'A2.1': 'PHIẾU CHẤM PHẢN BIỆN ĐỘC LẬP (A2.1 — RUBRIC 3)',
  'A2.2': 'PHIẾU CHẤM HỘI ĐỒNG BẢO VỆ ĐATN (A2.2 — RUBRIC 4)',
};

interface PrintableEvaluationSheetProps {
  sheetCode: SheetCode;
  studentName: string;
  studentCode?: string | null;
  topicOrUnit?: string | null;
  evaluatorName?: string | null;
  items: RubricCriterionItem[];
  comments?: string | null;
  conclusionLabel?: string | null;
  extraNotes?: Array<{ label: string; value?: string | null }>;
}

export function PrintableEvaluationSheet({
  sheetCode,
  studentName,
  studentCode,
  topicOrUnit,
  evaluatorName,
  items,
  comments,
  conclusionLabel,
  extraNotes,
}: PrintableEvaluationSheetProps) {
  const total = computeRubricScore(items);

  const handlePrint = () => {
    const rowsHtml = items
      .map((item, idx) => {
        const sc =
          item.score ??
          (item.achieved !== undefined ? (item.achieved ? (item.max_score ?? 1) : 0) : item.raw_score ?? 0);
        const maxSc = item.max_score ?? (item.weight ? Number((item.weight * 10).toFixed(2)) : 1);
        return `<tr>
          <td style="text-align:center">${idx + 1}</td>
          <td>${item.criterion_code ?? ''}</td>
          <td>${item.criterion ?? item.label ?? ''}${item.clo_required ? ' <strong>(*)</strong>' : ''}</td>
          <td style="text-align:right">${maxSc.toFixed(2)}</td>
          <td style="text-align:right;font-weight:600">${Number(sc).toFixed(2)}</td>
          <td>${item.comment ?? ''}</td>
        </tr>`;
      })
      .join('');

    const extrasHtml = (extraNotes ?? [])
      .filter((e) => e.value)
      .map((e) => `<p><strong>${e.label}:</strong> ${e.value}</p>`)
      .join('');

    const html = `<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<title>${SHEET_TITLES[sheetCode]} - ${studentCode ?? studentName}</title>
<style>
  @page { size: A4; margin: 16mm; }
  body { font-family: "Times New Roman", serif; font-size: 12.5pt; line-height: 1.4; color: #111; max-width: 780px; margin: 0 auto; }
  h2 { text-align: center; font-size: 14pt; margin: 12px 0 4px; }
  .sub { text-align: center; font-style: italic; margin-bottom: 12px; }
  table { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 11.5pt; }
  th, td { border: 1px solid #333; padding: 5px 7px; vertical-align: top; }
  th { background: #f3f4f6; }
  .sign { margin-top: 28px; text-align: right; padding-right: 36px; }
</style>
</head>
<body>
  <div style="text-align:center"><strong>TRƯỜNG ĐẠI HỌC VINH</strong> · Học phần Thực tập và ĐATN (SWE30021)</div>
  <h2>${SHEET_TITLES[sheetCode]}</h2>
  <div class="sub">Chuẩn đánh giá Đề cương chi tiết 12 tín chỉ</div>
  <p><strong>Sinh viên:</strong> ${studentName}${studentCode ? ` (${studentCode})` : ''}</p>
  ${topicOrUnit ? `<p><strong>Đề tài / Đơn vị thực tập:</strong> ${topicOrUnit}</p>` : ''}
  ${evaluatorName ? `<p><strong>Người đánh giá:</strong> ${evaluatorName}</p>` : ''}
  <table>
    <thead><tr><th style="width:36px">STT</th><th style="width:82px">Mã CLO</th><th>Tiêu chí đánh giá</th><th style="width:66px">Tối đa</th><th style="width:66px">Điểm</th><th>Ghi chú</th></tr></thead>
    <tbody>${rowsHtml}</tbody>
  </table>
  <p><strong>Tổng điểm phiếu ${sheetCode}:</strong> ${total.toFixed(2)} / 10.00 (<em>Bằng chữ: ${scoreToVietnameseWords(total)}</em>)</p>
  ${conclusionLabel ? `<p><strong>Kết luận:</strong> ${conclusionLabel}</p>` : ''}
  ${comments ? `<p><strong>Nhận xét &amp; Câu hỏi:</strong> ${comments}</p>` : ''}
  ${extrasHtml}
  <div class="sign"><strong>NGƯỜI CHẤM PHIẾU</strong><br/><span style="font-size:10.5pt">(Ký, ghi rõ họ tên)</span></div>
</body>
</html>`;

    const win = window.open('', '_blank', 'noopener,noreferrer,width=880,height=720');
    if (!win) return;
    win.document.write(html);
    win.document.close();
    win.focus();
    win.print();
  };

  return (
    <Button type="button" size="sm" variant="outline" onClick={handlePrint}>
      <Printer className="h-3.5 w-3.5" />
      In phiếu {sheetCode}
    </Button>
  );
}
