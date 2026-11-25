"""Generate scoped exports from the same redacted projections used by the API."""

import csv
import io
import os
import textwrap
from functools import lru_cache
from pathlib import Path
from threading import Lock

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.core.exceptions import DomainError

DEFAULT_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_LOCK = Lock()


def safe_cell(value):
    text = "" if value is None else str(value)
    prefix = text.lstrip().lstrip("\ufeff").lstrip()
    if text.startswith(("\t", "\r", "\n")) or prefix.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def rows(report, matches):
    yield ("Báo cáo kiểm tra tương đồng", report["report_id"])
    yield ("Phiên bản", report["version_id"])
    yield ("Tỷ lệ lexical (%)", report["lexical_percent"])
    yield ("Trạng thái", report["freshness"])
    yield ("Giới hạn", report["disclaimer"])
    if report["redacted"]:
        yield ("Bằng chứng", "Đã ẩn theo quyền xử lý dữ liệu")
    for match in matches:
        yield (
            "Nguồn ẩn danh",
            match["source_label"],
            match["type"],
            match["target_token_span"],
            match["target_excerpt"],
        )


def csv_bytes(report, matches):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerows([safe_cell(cell) for cell in row] for row in rows(report, matches))
    return output.getvalue().encode("utf-8-sig")


@lru_cache
def vietnamese_font(path):
    if not Path(path).is_file():
        raise DomainError(503, "EXPORT_FONT_UNAVAILABLE", "Chưa cấu hình phông chữ PDF tiếng Việt")
    with FONT_LOCK:
        pdfmetrics.registerFont(TTFont("DATN Vietnamese", path))
    return "DATN Vietnamese"


def pdf_bytes(report, matches):
    font = vietnamese_font(os.environ.get("AI_EXPORT_FONT_PATH") or DEFAULT_FONT)
    output = io.BytesIO()
    pdf = Canvas(output, invariant=True, pageCompression=1)
    pdf.setTitle("Báo cáo kiểm tra tương đồng")
    y = 790
    pdf.setFont(font, 10)
    for row in rows(report, matches):
        line = " | ".join(str(value) for value in row if value is not None)
        for part in textwrap.wrap(line, width=82):
            if y < 55:
                pdf.showPage()
                pdf.setFont(font, 10)
                y = 790
            pdf.drawString(42, y, part)
            y -= 16
    pdf.save()
    return output.getvalue()
