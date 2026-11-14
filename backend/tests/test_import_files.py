import io
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook

from app.core.exceptions import DomainError
from app.modules.academic.import_files import parse_enrollment_file


def workbook_bytes(row):
    book = Workbook()
    book.active.append(row)
    output = io.BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def test_xlsx_preserves_identifiers_as_text_and_does_not_evaluate_formulas():
    result = parse_enrollment_file(
        "official.xlsx", workbook_bytes(["00123", "Tên, Sinh viên", "CLASS"])
    )
    assert result[0].student_code == "00123"
    assert result[0].full_name == "Tên, Sinh viên"
    with pytest.raises(DomainError):
        parse_enrollment_file(
            "formula.xlsx",
            workbook_bytes(['=HYPERLINK("https://attacker.example")', "Tên", "CLASS"]),
        )
    with pytest.raises(DomainError):
        parse_enrollment_file("numeric.xlsx", workbook_bytes([123, "Tên", "CLASS"]))


def test_xlsx_rejects_bad_archive_and_expansion_bomb():
    with pytest.raises(DomainError):
        parse_enrollment_file("fake.xlsx", b"not a zip file")
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", "0" * 1024 * 1024)
    with pytest.raises(DomainError):
        parse_enrollment_file("bomb.xlsx", buffer.getvalue())


def test_import_rejects_invalid_size_encoding_columns_or_excess_rows():
    for filename, content in [
        ("empty.csv", b""),
        ("large.csv", b"x" * (2 * 1024 * 1024 + 1)),
        ("encoding.csv", b"\xff\xfe"),
        ("columns.csv", b"one,two,four,extra"),
        ("many.csv", b"code,name,class\n" * 501),
        ("wrong.exe", b"code,name,class"),
    ]:
        with pytest.raises(DomainError):
            parse_enrollment_file(filename, content)
