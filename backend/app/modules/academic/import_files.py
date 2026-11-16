import csv
import io
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import ValidationError

from app.core.exceptions import DomainError
from app.modules.academic.schemas import (
    EligibilityRow,
    EnrollmentRow,
    StudentAccountRow,
    UnifiedStudentRow,
)


def read_import_rows(filename: str, content: bytes, columns=3, max_rows=500):
    """Read actual CSV/XLSX bytes; do not evaluate formulas or infer unknown profiles."""
    if not content or len(content) > 2 * 1024 * 1024:
        raise DomainError(422, "IMPORT_SIZE", "File import phải từ 1 byte đến 2 MB")
    try:
        if filename.lower().endswith(".csv"):
            values = csv.reader(io.StringIO(content.decode("utf-8-sig")), strict=True)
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
                if (sheet.max_row or 0) > max_rows or (sheet.max_column or 0) > columns:
                    raise ValueError("Worksheet exceeds row/column limit")
                values = []
                for cells in sheet.iter_rows(max_row=max_rows, max_col=columns):
                    if any(cell.data_type == "f" for cell in cells):
                        raise ValueError("Formula cells are not accepted")
                    if any(
                        cell.value is not None and not isinstance(cell.value, str) for cell in cells
                    ):
                        raise ValueError(
                            "Identifiers and names must be text, preserving leading zeroes"
                        )
                    values.append([cell.value or "" for cell in cells])
            finally:
                book.close()
        else:
            raise ValueError("Only CSV UTF-8 or XLSX is accepted")
        result = []
        for line in values:
            if not line or not any(cell.strip() for cell in line):
                continue
            if len(line) != columns:
                raise ValueError("Unexpected column count")
            result.append([cell.strip() for cell in line])
            if len(result) > max_rows:
                raise ValueError("Too many records")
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
        raise DomainError(
            422,
            "IMPORT_FORMAT",
            f"File không hợp lệ: CSV UTF-8/XLSX cần {columns} cột dạng text, không công thức và tối đa {max_rows} dòng",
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
    rows = read_import_rows(filename, content, columns=4, max_rows=501)
    header = ["student_code", "full_name", "email", "username"]
    if rows[0] != header or len(rows) < 2:
        raise DomainError(
            422,
            "IMPORT_HEADER",
            "Cần header student_code,full_name,email,username và 1–500 dòng hồ sơ",
        )
    try:
        return [StudentAccountRow(**dict(zip(header, row, strict=True))) for row in rows[1:]]
    except ValidationError as exc:
        raise DomainError(422, "IMPORT_FORMAT", "Cột hồ sơ vượt kích thước cho phép") from exc


def parse_unified_student_file(filename: str, content: bytes):
    rows = read_import_rows(filename, content, columns=7, max_rows=501)
    header = [
        "student_code",
        "full_name",
        "email",
        "username",
        "class_code",
        "eligible_status",
        "reason",
    ]
    if rows[0] != header or len(rows) < 2:
        raise DomainError(
            422,
            "IMPORT_HEADER",
            "Cần header student_code,full_name,email,username,class_code,eligible_status,reason và 1–500 dòng",
        )
    try:
        return [UnifiedStudentRow(**dict(zip(header, row, strict=True))) for row in rows[1:]]
    except ValidationError as exc:
        raise DomainError(422, "IMPORT_FORMAT", "Cột dữ liệu vượt kích thước cho phép") from exc
