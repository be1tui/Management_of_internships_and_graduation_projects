import csv
import io
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.core.exceptions import DomainError
from app.modules.academic.schemas import EnrollmentRow


def parse_enrollment_file(filename: str, content: bytes):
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
                if (sheet.max_row or 0) > 500 or (sheet.max_column or 0) > 3:
                    raise ValueError("Worksheet exceeds row/column limit")
                values = []
                for cells in sheet.iter_rows(max_row=500, max_col=3):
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
            if len(line) != 3:
                raise ValueError("Exactly three columns are required")
            result.append(
                EnrollmentRow(
                    student_code=line[0].strip(),
                    full_name=line[1].strip(),
                    class_code=line[2].strip(),
                )
            )
            if len(result) > 500:
                raise ValueError("Too many records")
        if not 1 <= len(result) <= 500:
            raise ValueError("Expected 1-500 nonempty rows")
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
            "File không hợp lệ: CSV UTF-8/XLSX cần 3 cột dạng text mã SV,họ tên,lớp, không header/công thức và tối đa 500 dòng",
        ) from exc
