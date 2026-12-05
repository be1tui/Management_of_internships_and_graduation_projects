import io
from decimal import Decimal
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook

from app.core.exceptions import DomainError
from app.modules.academic.import_files import (
    build_student_accounts_template_xlsx,
    build_unified_student_template_xlsx,
    parse_enrollment_file,
    parse_gpa_cell,
    parse_student_accounts_file,
    parse_unified_student_file,
)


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


def _workbook_rows(rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    output = io.BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def test_parse_gpa_cell_validation_and_normalization():
    assert parse_gpa_cell(None) == (None, None)
    assert parse_gpa_cell("   ") == (None, None)
    assert parse_gpa_cell("3.45") == (Decimal("3.45"), None)
    assert parse_gpa_cell("3,45") == (Decimal("3.45"), None)
    assert parse_gpa_cell("0") == (Decimal("0.00"), None)
    assert parse_gpa_cell("4.00") == (Decimal("4.00"), None)
    for bad in ["-0.01", "4.01", "3.456", "abc", "NaN", "Infinity"]:
        val, err = parse_gpa_cell(bad)
        assert val is None and err is not None


def test_unified_and_accounts_files_support_optional_gpa_and_xlsx_templates():
    # Legacy 7-col unified CSV still valid
    legacy_unified = (
        "student_code,full_name,email,username,class_code,eligible_status,reason\n"
        "00123,Nguyễn Văn An,an@example.com,sv_an,D21CNTT01,APPROVED,Đủ điều kiện tham gia\n"
    ).encode("utf-8")
    parsed_legacy = parse_unified_student_file("legacy.csv", legacy_unified)
    assert parsed_legacy[0].student_code == "00123" and parsed_legacy[0].gpa == ""

    # 8-col unified XLSX with numeric float GPA + leading zero student_code + empty GPA row
    xlsx_unified = _workbook_rows(
        [
            [
                "student_code",
                "full_name",
                "email",
                "username",
                "class_code",
                "eligible_status",
                "reason",
                "gpa",
            ],
            ["00123", "Nguyễn Văn An", "an@example.com", "sv_an", "D21CNTT01", "APPROVED", "Đủ điều kiện", 3.45],
            ["00124", "Trần Thị Bình", "binh@example.com", "sv_binh", "D21CNTT01", "APPROVED", "Đủ điều kiện", None],
        ]
    )
    parsed_xlsx = parse_unified_student_file("unified.xlsx", xlsx_unified)
    assert parsed_xlsx[0].student_code == "00123" and parsed_xlsx[0].gpa == "3.45"
    assert parsed_xlsx[1].gpa == ""

    # Formula in GPA cell still rejected
    formula_xlsx = _workbook_rows(
        [
            [
                "student_code",
                "full_name",
                "email",
                "username",
                "class_code",
                "eligible_status",
                "reason",
                "gpa",
            ],
            ["00123", "Nguyễn Văn An", "an@example.com", "sv_an", "D21CNTT01", "APPROVED", "Đủ điều kiện", "=3.5"],
        ]
    )
    with pytest.raises(DomainError):
        parse_unified_student_file("formula.xlsx", formula_xlsx)

    # Numeric student_code still rejected even when GPA is numeric
    numeric_code_xlsx = _workbook_rows(
        [
            ["student_code", "full_name", "email", "username", "gpa"],
            [123, "Nguyễn Văn An", "an@example.com", "sv_an", 3.45],
        ]
    )
    with pytest.raises(DomainError):
        parse_student_accounts_file("bad_code.xlsx", numeric_code_xlsx)

    # Round-trip generated Excel templates
    unified_tpl = parse_unified_student_file("template.xlsx", build_unified_student_template_xlsx())
    assert len(unified_tpl) == 2
    assert unified_tpl[0].student_code == "00110001"
    assert unified_tpl[0].gpa == "3.45"

    accounts_tpl = parse_student_accounts_file("accounts_template.xlsx", build_student_accounts_template_xlsx())
    assert len(accounts_tpl) == 2
    assert accounts_tpl[0].student_code == "00110001"
    assert accounts_tpl[0].gpa == "3.45"
