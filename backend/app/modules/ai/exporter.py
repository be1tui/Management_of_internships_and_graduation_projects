"""Generate scoped exports from the same redacted projections used by the API."""

import csv
import hashlib
import io
import json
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


def compute_report_hash(report, matches) -> str:
    """Deterministic SHA-256 integrity hash over report summary and visible evidence."""
    payload = {
        "report_id": str(report.get("report_id") or ""),
        "version_id": str(report["version_id"]) if report.get("version_id") else None,
        "generation": report.get("generation"),
        "check_scope": report.get("check_scope") or "INTERNAL",
        "lexical_percent": (
            float(report["lexical_percent"]) if report.get("lexical_percent") is not None else None
        ),
        "semantic_only_percent": (
            float(report["semantic_only_percent"])
            if report.get("semantic_only_percent") is not None
            else None
        ),
        "eligible_tokens": report.get("eligible_tokens"),
        "matched_tokens": report.get("matched_tokens"),
        "snapshot_at": str(report.get("snapshot_at") or ""),
        "redacted": bool(report.get("redacted")),
        "matches": sorted(
            [
                {
                    "id": str(m["id"]),
                    "type": m["type"],
                    "source_label": m["source_label"],
                    "source_category": m.get("source_category") or "INTERNAL",
                    "target_token_span": list(m["target_token_span"]),
                    "matched_tokens": m.get("matched_tokens"),
                }
                for m in matches
            ],
            key=lambda item: (
                item["source_label"],
                item["target_token_span"],
                item["type"],
                item["id"],
            ),
        ),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def rows(report, matches):
    report_hash = report.get("report_hash") or compute_report_hash(report, matches)
    yield ("Báo cáo kiểm tra tương đồng", report["report_id"])
    yield ("Mã toàn vẹn SHA-256", report_hash)
    yield ("Phiên bản", report["version_id"])
    yield ("Phạm vi kiểm tra", report.get("check_scope") or "INTERNAL")
    yield ("Tỷ lệ lexical (%)", report["lexical_percent"])
    if breakdown := report.get("source_breakdown"):
        if not report["redacted"]:
            yield (
                "Phân tách nguồn",
                f"Nội bộ={breakdown.get('internal_percent')}%; "
                f"Học thuật={breakdown.get('academic_percent')}%; "
                f"Internet={breakdown.get('internet_percent')}%; "
                f"Tổng={breakdown.get('overall_percent')}%",
            )
    yield ("Trạng thái", report["freshness"])
    yield ("Giới hạn", report["disclaimer"])
    if report["redacted"]:
        yield ("Bằng chứng", "Đã ẩn theo quyền xử lý dữ liệu")
    for match in matches:
        if match.get("source_category") in {"ACADEMIC", "INTERNET"}:
            yield (
                "Nguồn ngoài công khai",
                match["source_label"],
                match.get("source_category"),
                match.get("source_title"),
                match.get("source_url"),
                match.get("source_doi"),
                match["type"],
                match["target_token_span"],
                match["target_excerpt"],
            )
        else:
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
