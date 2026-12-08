import csv
import io
import math
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import ValidationError

from app.core.exceptions import DomainError
from app.modules.academic.schemas import (
    EligibilityRow,
    EnrollmentRow,
    StudentAccountRow,
    UnifiedStudentRow,
)

GPA_ERROR_MSG = "GPA phải là số thập phân thang 4.0 (0.00–4.00, tối đa 2 chữ số thập phân)"


def parse_gpa_cell(raw: str | None) -> tuple[Decimal | None, str | None]:
    """Validate and normalize an optional GPA cell on scale 0.00..4.00."""
    if raw is None:
        return None, None
    cleaned = raw.strip().replace(",", ".")
    if not cleaned:
        return None, None
    try:
        val = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None, GPA_ERROR_MSG
    if not val.is_finite():
        return None, GPA_ERROR_MSG
    if val < Decimal("0") or val > Decimal("4"):
        return None, GPA_ERROR_MSG
    exp = val.normalize().as_tuple().exponent
    if not isinstance(exp, int) or exp < -2:
        return None, GPA_ERROR_MSG
    return val.quantize(Decimal("0.01")), None


def _cell_to_text(cell, allow_numeric: bool) -> str:
    val = cell.value
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    if allow_numeric and not isinstance(val, bool) and isinstance(val, (int, float)):
        if isinstance(val, float) and not math.isfinite(val):
            raise ValueError("Non-finite numeric value")
        return format(Decimal(str(val)), "f")
    raise ValueError("Identifiers and names must be text, preserving leading zeroes")


def read_import_rows(
    filename: str,
    content: bytes,
    columns=3,
    max_rows=500,
    allowed_columns: tuple[int, ...] | None = None,
    numeric_columns: set[int] | None = None,
):
    """Read actual CSV/XLSX bytes; do not evaluate formulas or infer unknown profiles."""
    if not content or len(content) > 2 * 1024 * 1024:
        raise DomainError(422, "IMPORT_SIZE", "File import phải từ 1 byte đến 2 MB")
    valid_cols = set(allowed_columns) if allowed_columns else {columns}
    max_cols = max(valid_cols)
    min_cols = min(valid_cols)
    try:
        result = []
        if filename.lower().endswith(".csv"):
            values = csv.reader(io.StringIO(content.decode("utf-8-sig")), strict=True)
            expected_cols = columns if not allowed_columns else None
            for line in values:
                if not line or not any(cell.strip() for cell in line):
                    continue
                if expected_cols is None:
                    if len(line) not in valid_cols:
                        raise ValueError("Unexpected column count")
                    expected_cols = len(line)
                elif len(line) != expected_cols:
                    raise ValueError("Unexpected column count")
                result.append([cell.strip() for cell in line])
                if len(result) > max_rows:
                    raise ValueError("Too many records")
        elif filename.lower().endswith(".xlsx"):
            with ZipFile(io.BytesIO(content)) as archive:
                entries = archive.infolist()
                if (
                    len(entries) > 2000
                    or sum(item.file_size for item in entries) > 10 * 1024 * 1024
                    or any(item.file_size > max(item.compress_size, 1) * 100 for item in entries)
                ):
                    raise ValueError("Archive exceeds safe expansion limit")
                if any(
                    "vbaProject" in item.filename or "externalLinks/" in item.filename
                    for item in entries
                ):
                    raise ValueError("Macros and external links not accepted")
            book = load_workbook(
                io.BytesIO(content), read_only=True, data_only=False, keep_links=False
            )
            try:
                sheet = book.worksheets[0]
                if (sheet.max_row or 0) > max_rows or (sheet.max_column or 0) > max_cols:
                    raise ValueError("Worksheet exceeds row/column limit")
                expected_cols = columns if not allowed_columns else None
                for cells in sheet.iter_rows(max_row=max_rows, max_col=max_cols):
                    if any(cell.data_type == "f" for cell in cells):
                        raise ValueError("Formula cells are not accepted")
                    if not cells or not any(
                        (str(c.value).strip() if c.value is not None else "") for c in cells
                    ):
                        continue
                    if expected_cols is None:
                        trimmed = list(cells)
                        while len(trimmed) > min_cols and (
                            trimmed[-1].value is None
                            or (isinstance(trimmed[-1].value, str) and not trimmed[-1].value.strip())
                        ):
                            trimmed.pop()
                        if len(trimmed) not in valid_cols:
                            raise ValueError("Unexpected column count")
                        expected_cols = len(trimmed)
                        row_cells = trimmed
                        is_header = True
                    else:
                        if len(cells) < expected_cols:
                            raise ValueError("Unexpected column count")
                        for extra in cells[expected_cols:]:
                            if extra.value is not None and str(extra.value).strip():
                                raise ValueError("Unexpected column count")
                        row_cells = list(cells[:expected_cols])
                        is_header = False

                    parsed_line = []
                    for idx, cell in enumerate(row_cells):
                        allow_num = bool(not is_header and numeric_columns and idx in numeric_columns)
                        parsed_line.append(_cell_to_text(cell, allow_numeric=allow_num).strip())
                    result.append(parsed_line)
                    if len(result) > max_rows:
                        raise ValueError("Too many records")
            finally:
                book.close()
        else:
            raise ValueError("Only CSV UTF-8 or XLSX is accepted")
        if not 1 <= len(result) <= max_rows:
            raise ValueError("Unexpected row count")
        return result
    except (
        UnicodeError,
        csv.Error,
        ValueError,
        BadZipFile,
        InvalidFileException,
        IndexError,
        KeyError,
        ParseError,
        DefusedXmlException,
    ) as exc:
        cols_desc = (
            str(columns)
            if not allowed_columns
            else " hoặc ".join(str(c) for c in sorted(valid_cols))
        )
        raise DomainError(
            422,
            "IMPORT_FORMAT",
            f"File không hợp lệ: CSV UTF-8/XLSX cần {cols_desc} cột dạng text, không công thức và tối đa {max_rows} dòng",
        ) from exc


def parse_enrollment_file(filename: str, content: bytes):
    try:
        return [
            EnrollmentRow(student_code=row[0], full_name=row[1], class_code=row[2])
            for row in read_import_rows(filename, content)
        ]
    except ValidationError as exc:
        raise DomainError(422, "IMPORT_FORMAT", "Cột mã SV/họ tên/lớp không hợp lệ") from exc


def parse_eligibility_file(filename: str, content: bytes):
    rows = read_import_rows(filename, content, columns=3, max_rows=501)
    header = ["student_code", "status", "reason"]
    if rows[0] != header or len(rows) < 2:
        raise DomainError(
            422, "IMPORT_HEADER", "Cần header student_code,status,reason và 1–500 dòng"
        )
    try:
        return [EligibilityRow(**dict(zip(header, row, strict=True))) for row in rows[1:]]
    except ValidationError as exc:
        raise DomainError(
            422,
            "IMPORT_FORMAT",
            "Mã SV, trạng thái PENDING/APPROVED/REJECTED hoặc lý do tối thiểu 5 ký tự không hợp lệ",
        ) from exc


def parse_student_accounts_file(filename: str, content: bytes):
    rows = read_import_rows(
        filename,
        content,
        columns=4,
        max_rows=501,
        allowed_columns=(4, 5),
        numeric_columns={4},
    )
    base_header = ["student_code", "full_name", "email", "username"]
    gpa_header = [*base_header, "gpa"]
    if rows[0] not in (base_header, gpa_header) or len(rows) < 2:
        raise DomainError(
            422,
            "IMPORT_HEADER",
            "Cần header student_code,full_name,email,username[,gpa] và 1–500 dòng hồ sơ",
        )
    header = rows[0]
    try:
        return [StudentAccountRow(**dict(zip(header, row, strict=True))) for row in rows[1:]]
    except ValidationError as exc:
        raise DomainError(422, "IMPORT_FORMAT", "Cột hồ sơ vượt kích thước cho phép") from exc


def parse_unified_student_file(filename: str, content: bytes):
    rows = read_import_rows(
        filename,
        content,
        columns=7,
        max_rows=501,
        allowed_columns=(7, 8),
        numeric_columns={7},
    )
    base_header = [
        "student_code",
        "full_name",
        "email",
        "username",
        "class_code",
        "eligible_status",
        "reason",
    ]
    gpa_header = [*base_header, "gpa"]
    if rows[0] not in (base_header, gpa_header) or len(rows) < 2:
        raise DomainError(
            422,
            "IMPORT_HEADER",
            "Cần header student_code,full_name,email,username,class_code,eligible_status,reason[,gpa] và 1–500 dòng",
        )
    header = rows[0]
    try:
        return [UnifiedStudentRow(**dict(zip(header, row, strict=True))) for row in rows[1:]]
    except ValidationError as exc:
        raise DomainError(422, "IMPORT_FORMAT", "Cột dữ liệu vượt kích thước cho phép") from exc


def _build_template_xlsx(
    sheet_title: str,
    headers: list[str],
    sample_rows: list[list[str | float]],
    widths: list[int],
    gpa_col_index: int,
) -> bytes:
    book = Workbook()
    ws = book.active
    ws.title = sheet_title
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        ws.cell(row=1, column=col_idx).font = Font(bold=True)
    for row_idx, row in enumerate(sample_rows, start=2):
        ws.append(row)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            if col_idx == gpa_col_index:
                cell.number_format = "0.00"
            else:
                cell.number_format = "@"
    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    out = io.BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def build_unified_student_template_xlsx() -> bytes:
    """Create sample XLSX template for unified 1-file student onboarding (with GPA)."""
    return _build_template_xlsx(
        sheet_title="ImportSinhVien",
        headers=[
            "student_code",
            "full_name",
            "email",
            "username",
            "class_code",
            "eligible_status",
            "reason",
            "gpa",
        ],
        sample_rows=[
            [
                "00110001",
                "Nguyễn Văn An",
                "an.00110001@sv.datn.edu.vn",
                "sv_00110001",
                "D21CNTT01",
                "APPROVED",
                "Đủ điều kiện tham gia đợt",
                3.45,
            ],
            [
                "00110002",
                "Trần Thị Bình",
                "binh.00110002@sv.datn.edu.vn",
                "sv_00110002",
                "D21CNTT01",
                "APPROVED",
                "Đủ điều kiện tham gia đợt",
                2.85,
            ],
        ],
        widths=[16, 24, 30, 18, 15, 16, 30, 10],
        gpa_col_index=8,
    )


def build_student_accounts_template_xlsx() -> bytes:
    """Create sample XLSX template for student accounts import (with GPA)."""
    return _build_template_xlsx(
        sheet_title="TaiKhoanSinhVien",
        headers=["student_code", "full_name", "email", "username", "gpa"],
        sample_rows=[
            [
                "00110001",
                "Nguyễn Văn An",
                "an.00110001@sv.datn.edu.vn",
                "sv_00110001",
                3.45,
            ],
            [
                "00110002",
                "Trần Thị Bình",
                "binh.00110002@sv.datn.edu.vn",
                "sv_00110002",
                2.85,
            ],
        ],
        widths=[16, 24, 30, 18, 10],
        gpa_col_index=5,
    )
