"""CPU-side extraction. Called inside the offline parser container."""

import io
import math
from collections import Counter
from zipfile import ZipFile

from docx.oxml import parse_xml
from docx.oxml.ns import qn
from PIL import Image
from pypdf import PdfReader

from app.core.exceptions import DomainError
from app.modules.ai.document import Block, PageCoverage, ParsedDocument, ParserError
from app.modules.ai.normalization import prepare
from app.modules.files.validation import MIMES, validate_file

MAX_PAGES = 300
MAX_BLOCKS = 25_000
MAX_PIXELS = 20_000_000
MAX_CHARS = 2_000_000


class Blocks:
    def __init__(self, result):
        self.result = result
        self.chars = 0

    def add(self, block):
        self.chars += len(block.text)
        if len(self.result.blocks) >= MAX_BLOCKS or self.chars > MAX_CHARS:
            raise ParserError("DOCUMENT_LIMIT")
        self.result.blocks.append(block)


def check_pixels(width, height):
    if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
        raise ParserError("IMAGE_LIMIT")


def pdf_images(resources, visited):
    images = False
    if "/XObject" not in resources:
        return False
    for ref in resources["/XObject"].values():
        obj = ref.get_object()
        if id(obj) in visited:
            continue
        visited.add(id(obj))
        if obj.get("/Subtype") == "/Image":
            check_pixels(int(obj["/Width"]), int(obj["/Height"]))
            images = True
        elif obj.get("/Subtype") == "/Form":
            images |= pdf_images(obj.get("/Resources", {}), visited)
    return images


def pdf_page(page, number, doc, blocks):
    resources = page.get("/Resources", {})
    if hasattr(resources, "get_object"):
        resources = resources.get_object()
    has_image = pdf_images(resources, set())
    fragments = []
    fragment_chars = 0

    def visit(text, cm, tm, font, size):
        nonlocal fragment_chars
        if not text:
            return
        fragment_chars += len(text)
        if fragment_chars > MAX_CHARS or len(fragments) >= MAX_BLOCKS:
            raise ParserError("DOCUMENT_LIMIT")
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        origin = (x, y) if math.isfinite(x) and math.isfinite(y) else None
        fragments.append((text, origin))
        font_name = str((font or {}).get("/BaseFont", "")).split("+")[-1].lower().lstrip("/")
        if font_name.startswith(("vni-", ".vn")):
            doc.warn(f"LEGACY_FONT_UNCERTAIN:{number}")
            doc.status = "PARTIAL"
        if size and abs(size) < 3:
            doc.warn("SMALL_TEXT")

    def operand(op, args, cm, tm):
        nonlocal has_image
        if op == b"INLINE IMAGE":
            has_image = True
            dims = args["settings"]
            check_pixels(
                int(dims.get("/W", dims.get("/Width", 0))),
                int(dims.get("/H", dims.get("/Height", 0))),
            )
        if (op == b"g" and args == [1]) or (op == b"rg" and args == [1, 1, 1]):
            doc.warn("WHITE_FILL_PRESENT")

    text = page.extract_text(visitor_text=visit, visitor_operand_before=operand)
    if not text.strip():
        if not has_image and not page.get("/Annots") and not page.get("/Contents"):
            return "blank"
        return "unassessed"
    if "\ufffd" in text or any(0xE000 <= ord(c) <= 0xF8FF for c in text):
        doc.warn(f"FONT_MAPPING_UNCERTAIN:{number}")
        doc.status = "PARTIAL"
    if "".join(t for t, _ in fragments) != text:
        fragments = [(text, None)]
    xs = [p[0] for t, p in fragments if p and t.strip()]
    if xs and max(xs) - min(xs) > float(page.mediabox.width) * 0.25:
        doc.warn(f"READING_ORDER_UNCERTAIN:{number}")
    for i, (value, origin) in enumerate(fragments):
        if value.strip():
            blocks.add(Block(id=f"p{number}/b{i}", text=value, page=number, origin=origin))
    return "mixed" if has_image else "extracted"


def extract_pdf(content):
    doc = ParsedDocument(parser_revision="pypdf-7.1.0-v1", pages=[])
    reader = PdfReader(io.BytesIO(content), strict=True)
    if len(reader.pages) > MAX_PAGES:
        raise ParserError("PAGE_LIMIT")
    blocks = Blocks(doc)
    edges = {}
    for number, page in enumerate(reader.pages, 1):
        start = len(doc.blocks)
        try:
            state = pdf_page(page, number, doc, blocks)
        except (ParserError, MemoryError, RecursionError):
            raise
        except Exception:
            del doc.blocks[start:]
            state = "failed"
        doc.pages.append(PageCoverage(page=number, state=state))
        if state in {"failed", "mixed", "unassessed"}:
            doc.status = "PARTIAL"
            doc.warn(f"PAGE_{state.upper()}:{number}")
        for block in doc.blocks[start:]:
            if block.origin and len(block.text.strip()) <= 100:
                y = block.origin[1]
                height = float(page.mediabox.height)
                top = float(page.mediabox.top)
                bottom = float(page.mediabox.bottom)
                edge = (
                    "header"
                    if y >= top - height * 0.08
                    else "footer"
                    if y <= bottom + height * 0.08
                    else None
                )
                if edge:
                    edges.setdefault((edge, block.text.strip()), []).append(block)
    for (edge, _), occurrences in edges.items():
        if len({b.page for b in occurrences}) >= 3:
            for block in occurrences:
                block.kind = edge
    counts = Counter(p.state for p in doc.pages)
    doc.coverage.update(
        total_pages=len(doc.pages),
        extracted_pages=counts["extracted"] + counts["mixed"],
        mixed_pages=counts["mixed"],
        unassessed_pages=counts["unassessed"],
        failed_pages=counts["failed"],
        blank_pages=counts["blank"],
        ocr_pages=0,
    )
    return doc


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SKIP = {"del", "moveFrom", "delText"}
UNSUPPORTED = {
    "drawing",
    "pict",
    "object",
    "txbxContent",
    "altChunk",
    "footnoteReference",
    "endnoteReference",
    "sym",
    "oMath",
    "oMathPara",
    "AlternateContent",
    "subDoc",
}


def unsupported(doc, name):
    doc.warn("UNSUPPORTED_" + name.upper())
    doc.status = "PARTIAL"


def paragraph_text(node, doc):
    parts = []
    for item in node:
        name = item.tag.rsplit("}", 1)[-1] if isinstance(item.tag, str) else ""
        if name in SKIP:
            continue
        if name in UNSUPPORTED:
            unsupported(doc, name)
        elif item.tag == W + "t":
            parts.append(item.text or "")
        elif item.tag in {W + "tab", W + "br", W + "cr"}:
            parts.append("\t" if name == "tab" else "\n")
        elif item.tag == W + "softHyphen":
            parts.append("\u00ad")
        elif item.tag == W + "color" and item.get(qn("w:val"), "").upper() == "FFFFFF":
            doc.warn("WHITE_TEXT")
        elif item.tag == W + "sz" and item.get(qn("w:val"), "").isdigit():
            if int(item.get(qn("w:val"))) < 6:
                doc.warn("SMALL_TEXT")
        else:
            parts.append(paragraph_text(item, doc))
    return "".join(parts)


def word_blocks(node, path, doc, blocks):
    for i, child in enumerate(node):
        if not isinstance(child.tag, str):
            continue
        tag = child.tag.rsplit("}", 1)[-1]
        location = f"{path}/{tag}[{i}]"
        if tag in SKIP:
            continue
        if tag in UNSUPPORTED:
            unsupported(doc, tag)
        elif child.tag == W + "p":
            style = child.find("./" + W + "pPr/" + W + "pStyle")
            name = style.get(qn("w:val"), "").lower() if style is not None else ""
            kind = "heading" if name.startswith("heading") else "paragraph"
            if name.startswith("toc") and name[3:].isdigit():
                kind = "toc"
            if name == "bibliography":
                kind = "reference"
            if name == "sourcecode":
                kind = "source_code"
            blocks.add(Block(id=location, text=paragraph_text(child, doc), kind=kind))
        elif tag in {"tbl", "tr", "tc", "ins", "moveTo", "sdt", "sdtContent", "customXml"}:
            word_blocks(child, location, doc, blocks)
        elif tag not in {
            "sectPr",
            "tblPr",
            "trPr",
            "tcPr",
            "tblGrid",
            "sdtPr",
            "bookmarkStart",
            "bookmarkEnd",
            "proofErr",
        }:
            unsupported(doc, tag)


def extract_docx(content):
    doc = ParsedDocument(parser_revision="python-docx-1.2.0-oxml-v1")
    with ZipFile(io.BytesIO(content)) as archive:
        for name in archive.namelist():
            if name.startswith(("word/footnotes", "word/endnotes", "word/header", "word/footer")):
                unsupported(doc, name.split("/")[-1].split(".")[0])
            if name.startswith("word/media/") and not name.endswith("/"):
                try:
                    with archive.open(name) as stream, Image.open(stream) as image:
                        check_pixels(*image.size)
                except Image.DecompressionBombError as exc:
                    raise ParserError("IMAGE_LIMIT") from exc
                except OSError:
                    unsupported(doc, "media")
        # Read only this validated part. Never resolve package relationships.
        body = parse_xml(archive.read("word/document.xml")).find(W + "body")
        if body is None:
            raise ParserError("INVALID_DOCUMENT")
        word_blocks(body, "body", doc, Blocks(doc))
    doc.coverage.update(
        observed_blocks=len(doc.blocks),
        extracted_blocks=sum(bool(b.text.strip()) for b in doc.blocks),
    )
    return doc


def extract(content: bytes, mime_type: str, exclude_citations: bool = False) -> ParsedDocument:
    extensions = {MIMES[".pdf"]: ".pdf", MIMES[".docx"]: ".docx"}
    ext = extensions.get(mime_type)
    if not ext:
        raise ParserError("UNSUPPORTED_MIME")
    try:
        validate_file("report" + ext, mime_type, content, "REPORT")
        doc = extract_pdf(content) if ext == ".pdf" else extract_docx(content)
        return prepare(doc, exclude_citations)
    except DomainError as exc:
        raise ParserError(exc.code) from exc
