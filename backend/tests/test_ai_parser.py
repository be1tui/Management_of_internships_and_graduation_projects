"""Synthetic documents authored here. No academic or third-party document content."""

import hashlib
import io
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest
from docx import Document
from docx.oxml import OxmlElement
from pydantic import ValidationError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from app.modules.ai import extraction, normalization
from app.modules.ai.document import Block, ParsedDocument, ParserError
from app.modules.ai.extraction import extract
from app.modules.ai.normalization import prepare
from app.modules.ai.parser import FileTarget, IsolatedParser, QAParserSettings, parse_ready_file
from app.modules.files import storage
from app.modules.files.validation import MIMES

PDF, DOCX = MIMES[".pdf"], MIMES[".docx"]


def saved(document):
    out = io.BytesIO()
    if isinstance(document, PdfWriter):
        document.write(out)
    else:
        document.save(out)
    return out.getvalue()


def stream(data):
    obj = DecodedStreamObject()
    obj.set_data(data)
    return obj


def pdf_document(*, encrypted=False, image_width=1):
    doc = PdfWriter()
    page = doc.add_blank_page(width=600, height=800)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/ToUnicode"): doc._add_object(
                stream(
                    b"begincmap\n1 begincodespacerange\n<00> <FF>\nendcodespacerange\n"
                    b"1 beginbfchar\n<78> <0111>\nendbfchar\nendcmap"
                )
            ),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F"): doc._add_object(font)})}
    )
    page[NameObject("/Contents")] = doc._add_object(
        stream(
            b"BT /F 12 Tf 1 0 0 1 20 700 Tm (xong) Tj ET "
            b"BT /F 12 Tf 1 0 0 1 360 690 Tm (cot hai) Tj ET"
        )
    )
    doc.add_blank_page(width=600, height=800)
    image = stream(b"\0")
    image.update(
        {
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(image_width),
            NameObject("/Height"): NumberObject(1),
            NameObject("/ColorSpace"): NameObject("/DeviceGray"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        }
    )
    scan = doc.add_blank_page(width=600, height=800)
    scan[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/XObject"): DictionaryObject({NameObject("/Im"): doc._add_object(image)})}
    )
    scan[NameObject("/Contents")] = doc._add_object(stream(b"q /Im Do Q"))
    if encrypted:
        doc.encrypt("qa-fixture")
    return saved(doc)


def word_document():
    doc = Document()
    p = doc.add_paragraph("Đồ án ")
    for kind, value in [("del", "cũ"), ("ins", "mới")]:
        change = OxmlElement("w:" + kind)
        run = OxmlElement("w:r")
        text = OxmlElement("w:t")
        text.text = value
        run.append(text)
        change.append(run)
        p._p.append(change)
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "ô trái"
    table.cell(0, 1).add_table(rows=1, cols=1).cell(0, 0).text = "ô lồng"
    doc.add_paragraph("Sau bảng").add_run()._r.append(OxmlElement("w:footnoteReference"))
    doc.add_heading("Tài liệu tham khảo", level=1)
    doc.add_paragraph("Chỉ là đoạn văn bình thường.")
    return saved(doc)


def allow(monkeypatch, content):
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    monkeypatch.setenv("AI_PARSER_QA_CHECKSUMS", json.dumps([hashlib.sha256(content).hexdigest()]))
    monkeypatch.setenv(
        "AI_PARSER_QA_EXPIRES_AT", (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    )


def test_checksum_file_preserves_allowlist_and_expiry(monkeypatch, tmp_path):
    path = tmp_path / "fixtures.sha256"
    first = hashlib.sha256(b"phase8-fixture").hexdigest()
    second = hashlib.sha256(b"phase8-other-fixture").hexdigest()
    path.write_bytes(f"{first}\r\n{second}\n".encode("ascii"))
    monkeypatch.setenv("AI_PARSER_QA_CHECKSUMS_FILE", str(path))
    monkeypatch.setenv("AI_PARSER_QA_CHECKSUMS", "[]")
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    expiry = datetime.now(UTC) + timedelta(minutes=5)
    monkeypatch.setenv("AI_PARSER_QA_EXPIRES_AT", expiry.isoformat())
    settings = QAParserSettings()
    settings.require_checksum(first)
    with pytest.raises(ParserError, match="POLICY_BLOCKED"):
        settings.require_checksum("f" * 64)
    path.write_text(second + "\n", encoding="ascii")
    with pytest.raises(ParserError, match="POLICY_BLOCKED"):
        QAParserSettings().require_checksum(first)
    monkeypatch.setenv("AI_PARSER_QA_CHECKSUMS", json.dumps([first]))
    with pytest.raises(ValidationError, match="Chỉ cấu hình một nguồn"):
        QAParserSettings()
    monkeypatch.setenv("AI_PARSER_QA_CHECKSUMS", "[]")
    monkeypatch.setenv("AI_PARSER_QA_EXPIRES_AT", (expiry - timedelta(minutes=10)).isoformat())
    with pytest.raises(ParserError, match="POLICY_BLOCKED"):
        QAParserSettings().require_checksum(second)
    path.write_bytes(b"not-a-checksum\n")
    with pytest.raises(ValidationError, match="Allowlist QA"):
        QAParserSettings()
    path.unlink()
    with pytest.raises(ValidationError, match="Không đọc được allowlist"):
        QAParserSettings()
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "false")
    with pytest.raises(ParserError, match="NOT_ENABLED"):
        QAParserSettings().require_checksum(first)


def test_docx_order_final_view_table_paths_and_coverage():
    data = word_document()
    doc = extract(data, DOCX)
    blocks = [b for b in doc.blocks if b.text]
    assert [b.text for b in blocks[:4]] == ["Đồ án mới", "ô trái", "ô lồng", "Sau bảng"]
    assert len(set(b.id for b in blocks)) == len(blocks)
    assert blocks[2].id.count("/tc[") == 2
    assert doc.pages is None and all(b.page is None for b in blocks)
    assert doc.status == "PARTIAL" and "UNSUPPORTED_FOOTNOTEREFERENCE" in doc.warnings
    assert doc.coverage["excluded_tokens"] == 4
    assert doc.coverage["extracted_blocks"] == len(blocks)
    assert extract(data, DOCX) == doc


def test_pdf_unicode_columns_blank_and_scan_coverage():
    doc = extract(pdf_document(), PDF)
    assert [p.state for p in doc.pages] == ["extracted", "blank", "unassessed"]
    assert doc.status == "PARTIAL" and doc.coverage["ocr_pages"] == 0
    assert doc.tokens[0].normalized == "đong"
    assert doc.blocks[0].origin == (20, 700)
    assert "READING_ORDER_UNCERTAIN:1" in doc.warnings
    assert doc.coverage["total_pages"] == 3 and doc.coverage["extracted_pages"] == 1


def test_supported_document_complete_and_legacy_font_warning():
    word = Document()
    word.add_paragraph("Đồ án thử nghiệm.")
    result = extract(saved(word), DOCX)
    assert result.status == "COMPLETE" and result.eligible_tokens == 4
    assert result.original_spans(0, 4) == [(result.blocks[0].id, 0, 16)]
    writer = PdfWriter(clone_from=io.BytesIO(pdf_document()))
    writer.pages[0]["/Resources"]["/Font"]["/F"][NameObject("/BaseFont")] = NameObject("/VNI-Test")
    result = extract(saved(writer), PDF)
    assert "LEGACY_FONT_UNCERTAIN:1" in result.warnings


def test_normalization_offsets_unicode_and_policy():
    text = "📚 Đie\u0323\u0302n  ho\u200ḅc  aа  quy\u00ad\nển “trích dẫn” [1] cuối"

    def parse(flag):
        doc = ParsedDocument(parser_revision="test", blocks=[Block(id="b", text=text)])
        return prepare(doc, flag)

    kept, masked = parse(False), parse(True)
    assert [t.normalized for t in kept.tokens][:5] == ["điện", "học", "aа", "quyển", "trích"]
    assert kept.tokens[0].unaccented == "dien"
    assert text[kept.tokens[0].start : kept.tokens[0].end] == "Đie\u0323\u0302n"
    assert kept.tokens[0].start == 2 and len(kept.exclusions) == 0
    assert {"INVISIBLE_CHARACTER", "MIXED_SCRIPT"} <= set(kept.warnings)
    ex = masked.exclusions[0]
    assert text[ex.start : ex.end] == "“trích dẫn”"
    assert kept.eligible_tokens - masked.eligible_tokens == 2
    assert all(c.end <= ex.token_start or c.start >= ex.token_end for c in masked.chunks)


def test_chunks_overlap_keep_one_global_index_and_respect_blocks():
    doc = prepare(
        ParsedDocument(
            parser_revision="test",
            blocks=[Block(id="a", text="từ " * 351), Block(id="b", text="trang mới", page=2)],
        )
    )
    assert [(c.block, c.start, c.end) for c in doc.chunks] == [
        ("a", 0, 200),
        ("a", 150, 350),
        ("a", 300, 351),
        ("b", 351, 353),
    ]
    assert doc.eligible_tokens == 353
    assert doc.original_spans(350, 353) == [("a", 1050, 1052), ("b", 0, 9)]


def test_sentence_boundary_and_excluded_only():
    doc = prepare(
        ParsedDocument(
            parser_revision="test",
            blocks=[Block(id="a", text="từ " * 179 + "cuối. " + "mới " * 35)],
        )
    )
    assert [(c.start, c.end) for c in doc.chunks] == [(0, 180), (130, 215)]
    masked = prepare(
        ParsedDocument(parser_revision="test", blocks=[Block(id="a", text="Danh mục", kind="toc")])
    )
    assert masked.eligible_tokens == 0 and "NO_ELIGIBLE_TEXT" in masked.warnings
    assert not masked.chunks and masked.coverage["excluded_tokens"] == 2


def test_mixed_text_image_on_same_page_and_corrupt_pdf():
    writer = PdfWriter(clone_from=io.BytesIO(pdf_document()))
    text_page, _, scan = writer.pages
    text_page["/Resources"][NameObject("/XObject")] = scan["/Resources"]["/XObject"]
    contents = text_page["/Contents"].get_data() + b" q /Im Do Q"
    text_page[NameObject("/Contents")] = writer._add_object(stream(contents))
    data = saved(writer)
    result = extract(data, PDF)
    assert result.pages[0].state == "mixed" and result.coverage["mixed_pages"] == 1
    assert result.eligible_tokens > 0 and result.status == "PARTIAL"
    with pytest.raises(ParserError, match="FILE_CONTENT"):
        extract(data[:-12], PDF)


def test_archive_expansion_ratio_rejected_on_small_fixture():
    out = io.BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        archive.writestr("synthetic.txt", b"a" * 16000)
    with pytest.raises(ParserError, match="FILE_CONTENT"):
        extract(out.getvalue(), DOCX)


def test_checked_content_rejects_changed_storage_bytes(monkeypatch):
    data = b"synthetic"
    allow(monkeypatch, data)
    target = FileTarget(
        file_id=uuid4(), owner_id=uuid4(), checksum=hashlib.sha256(data).hexdigest()
    )
    row = dict(
        id=target.file_id,
        owner_id=target.owner_id,
        status="READY",
        scanned_at=datetime.now(UTC),
        size_bytes=len(data),
        sha256=target.checksum,
        object_key="fixture",
        mime_type=PDF,
    )
    monkeypatch.setattr(storage, "get", lambda _: b"unrelated")
    with pytest.raises(ParserError, match="FILE_INTEGRITY"):
        parse_ready_file(target, lambda _: row, IsolatedParser())
    monkeypatch.setattr(storage, "get", lambda _: data)
    grants = iter([row, None])
    with pytest.raises(ParserError, match="FILE_FORBIDDEN"):
        parse_ready_file(target, lambda _: next(grants), IsolatedParser())


@pytest.mark.parametrize(
    ("content", "mime", "error"),
    [
        (b"not a PDF", PDF, "FILE_CONTENT"),
        (b"not a DOCX", DOCX, "FILE_CONTENT"),
        (b"report", "application/msword", "UNSUPPORTED_MIME"),
        (pdf_document(encrypted=True), PDF, "FILE_CONTENT"),
        (pdf_document(), DOCX, "FILE_CONTENT"),
        (pdf_document(image_width=20_000_001), PDF, "IMAGE_LIMIT"),
    ],
)
def test_invalid_documents(content, mime, error):
    with pytest.raises(ParserError, match=error):
        extract(content, mime)


def test_archive_entry_limits_and_external_part_policy():
    # Small fixtures exercise the existing validator without allocating a large archive.
    data = word_document()
    for extra, value in [
        ("../invalid", b"x"),
        (
            "word/_rels/custom.xml.rels",
            b'<Relationships><Relationship TargetMode="External" Type="image" Target="urn:fixture"/></Relationships>',
        ),
    ]:
        out = io.BytesIO()
        with ZipFile(io.BytesIO(data)) as source, ZipFile(out, "w", ZIP_STORED) as dest:
            for name in source.namelist():
                dest.writestr(name, source.read(name))
            dest.writestr(extra, value)
        with pytest.raises(ParserError, match="FILE_CONTENT"):
            extract(out.getvalue(), DOCX)


def test_limits_and_no_text(monkeypatch):
    blank = PdfWriter()
    blank.add_blank_page(width=100, height=100)
    doc = extract(saved(blank), PDF)
    assert doc.eligible_tokens == 0 and "NO_EXTRACTABLE_TEXT" in doc.warnings
    monkeypatch.setattr(extraction, "MAX_PAGES", 2)
    with pytest.raises(ParserError, match="PAGE_LIMIT"):
        extract(pdf_document(), PDF)
    monkeypatch.setattr(normalization, "MAX_TOKENS", 1)
    with pytest.raises(ParserError, match="TOKEN_LIMIT"):
        extract(word_document(), DOCX)


@pytest.mark.parametrize(
    ("status", "scanned", "error"),
    [
        ("DELETED", True, "FILE_NOT_READY"),
        ("READY", False, "FILE_NOT_READY"),
        ("BLOCKED", True, "FILE_NOT_READY"),
        ("FAILED", False, "FILE_NOT_READY"),
    ],
)
def test_reject_file_before_read(monkeypatch, status, scanned, error):
    content = pdf_document()
    allow(monkeypatch, content)
    target = FileTarget(
        file_id=uuid4(), owner_id=uuid4(), checksum=hashlib.sha256(content).hexdigest()
    )
    row = dict(
        id=target.file_id,
        owner_id=target.owner_id,
        status=status,
        scanned_at=datetime.now(UTC) if scanned else None,
    )
    with pytest.raises(ParserError, match=error):
        parse_ready_file(target, lambda _: row, IsolatedParser())


def test_flag_manifest_and_expiry_fail_closed(monkeypatch):
    data = b"synthetic fixture"
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "false")
    with pytest.raises(ParserError, match="NOT_ENABLED"):
        IsolatedParser().parse(data, PDF)
    allow(monkeypatch, data)
    with pytest.raises(ParserError, match="POLICY_BLOCKED"):
        QAParserSettings().require_checksum("0" * 64)
    monkeypatch.setenv("AI_PARSER_QA_EXPIRES_AT", datetime.now(UTC).isoformat())
    with pytest.raises(ParserError, match="POLICY_BLOCKED"):
        IsolatedParser().parse(data, PDF)


def test_merge_ocr_updates_unassessed_pages_and_chunks():
    from app.modules.ai.ocr import merge_ocr_into_document

    doc = extract(pdf_document(), PDF)
    assert [p.state for p in doc.pages] == ["extracted", "blank", "unassessed"]
    merged = merge_ocr_into_document(
        doc,
        {3: [{"text": "Nội dung nhận dạng từ ảnh scan tiếng Việt.", "confidence": 0.96}]},
    )
    assert [p.state for p in merged.pages] == ["extracted", "blank", "ocr"]
    assert merged.coverage["ocr_pages"] == 1
    assert merged.coverage["unassessed_pages"] == 0
    assert merged.status == "COMPLETE"
    assert "OCR_APPLIED:1" in merged.warnings
    assert any("scan" in t.normalized for t in merged.tokens)


def test_pdf_open_action_goto_allowed_but_js_blocked():
    from pypdf.generic import ArrayObject, DictionaryObject, TextStringObject

    from app.core.exceptions import DomainError
    from app.modules.files.validation import validate_file

    writer = PdfWriter(clone_from=io.BytesIO(pdf_document()))
    writer._root_object[NameObject("/OpenAction")] = ArrayObject(
        [writer.pages[0].indirect_reference, NameObject("/Fit")]
    )
    assert validate_file("goto.pdf", PDF, saved(writer), "REPORT") == PDF

    bad = PdfWriter(clone_from=io.BytesIO(pdf_document()))
    bad._root_object[NameObject("/OpenAction")] = DictionaryObject(
        {
            NameObject("/S"): NameObject("/JavaScript"),
            NameObject("/JS"): TextStringObject("app.alert(1)"),
        }
    )
    with pytest.raises(DomainError) as exc:
        validate_file("bad.pdf", PDF, saved(bad), "REPORT")
    assert exc.value.code == "FILE_CONTENT"
