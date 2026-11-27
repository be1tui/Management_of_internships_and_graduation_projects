import io
import unicodedata
import warnings
from pathlib import PurePosixPath
from zipfile import ZipFile

from defusedxml import ElementTree
from PIL import Image
from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

from app.core.exceptions import DomainError

MB = 1024 * 1024
MIMES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".zip": "application/zip",
}
RULES = {
    "CV": ({".pdf", ".docx"}, 10 * MB),
    "TOPIC_DOCX": ({".docx", ".pdf"}, 20 * MB),
    "COMPANY_FORM": ({".pdf", ".docx", ".png", ".jpg", ".jpeg"}, 15 * MB),
    "REPORT": ({".pdf", ".docx"}, 30 * MB),
    "WEEKLY_EVIDENCE": ({".pdf", ".docx", ".png", ".jpg", ".jpeg", ".zip"}, 30 * MB),
    "AVATAR": ({".png", ".jpg", ".jpeg", ".webp"}, 5 * MB),
}
DANGEROUS = {
    "exe",
    "com",
    "bat",
    "cmd",
    "ps1",
    "vbs",
    "js",
    "html",
    "htm",
    "svg",
    "scr",
    "msi",
    "dll",
    "jar",
    "php",
    "sh",
}
Image.MAX_IMAGE_PIXELS = 20_000_000


def inspect_archive(content, docx=False):
    with ZipFile(io.BytesIO(content)) as archive:
        entries = archive.infolist()
        names = [e.filename for e in entries]
        if (
            not entries
            or len(entries) > 1000
            or len(set(names)) != len(names)
            or sum(e.file_size for e in entries) > 100 * MB
        ):
            raise ValueError("Archive expansion limit")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in entry.filename
                or ":" in entry.filename
                or entry.flag_bits & 1
                or (entry.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise ValueError("Unsafe/encrypted archive path")
            if entry.file_size > max(entry.compress_size, 1) * 100:
                raise ValueError("Archive compression ratio")
            # Read every member to check CRC and actual expansion without extraction.
            with archive.open(entry) as source:
                expanded = 0
                while chunk := source.read(65536):
                    expanded += len(chunk)
                    if expanded > min(entry.file_size, 100 * MB):
                        raise ValueError("Archive expansion mismatch")
        if docx:
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise ValueError("Missing DOCX structure")
            for name in names:
                lower = name.lower()
                if any(
                    part in lower for part in ["vbaproject", "activex/", "embeddings/", "afchunk"]
                ):
                    raise ValueError("Active DOCX content")
                if lower.endswith(".rels"):
                    root = ElementTree.fromstring(archive.read(name))
                    for rel in root:
                        if rel.attrib.get("TargetMode") == "External" and not (
                            rel.attrib.get("Type", "").endswith("/hyperlink")
                            and rel.attrib.get("Target", "").startswith(("https://", "http://"))
                        ):
                            raise ValueError("External document resource")
            types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
            namespace = "{http://schemas.openxmlformats.org/package/2006/content-types}"
            if (
                types.tag != namespace + "Types"
                or not any(
                    item.tag == namespace + "Override"
                    and item.attrib.get("PartName") == "/word/document.xml"
                    and item.attrib.get("ContentType")
                    == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
                    for item in types
                )
                or any("macroEnabled" in item.attrib.get("ContentType", "") for item in types)
            ):
                raise ValueError("Invalid DOCX content type")
            root = ElementTree.fromstring(archive.read("word/document.xml"))
            if root.tag != "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document":
                raise ValueError("Invalid document root")
            for node in root.iter():
                instruction = (node.text or "") if node.tag.endswith("}instrText") else ""
                instruction += " " + node.attrib.get(
                    "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}instr", ""
                )
                if any(
                    word in instruction.upper().split()
                    for word in {
                        "DDE",
                        "DDEAUTO",
                        "INCLUDETEXT",
                        "INCLUDEPICTURE",
                        "LINK",
                        "MACROBUTTON",
                    }
                ):
                    raise ValueError("External or executable document field")


def inspect_pdf(content):
    if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
        raise ValueError("Invalid PDF header/trailer")
    reader = PdfReader(io.BytesIO(content), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 2000:
        raise ValueError("Encrypted or excessive PDF")
    stack, seen = [reader.trailer], set()
    forbidden = {
        "/JavaScript",
        "/JS",
        "/AA",
        "/EmbeddedFiles",
        "/EmbeddedFile",
        "/Launch",
        "/RichMedia",
        "/XFA",
    }
    forbidden_actions = {
        "/JavaScript",
        "/Launch",
        "/URI",
        "/SubmitForm",
        "/ImportData",
        "/Named",
    }
    while stack:
        node = stack.pop()
        if isinstance(node, IndirectObject):
            key = (node.idnum, node.generation)
            if key in seen:
                continue
            seen.add(key)
            if len(seen) > 10000:
                raise ValueError("Excessive PDF objects")
            node = node.get_object()
        if isinstance(node, DictionaryObject):
            if forbidden.intersection(node.keys()) or str(node.get("/S", "")) in forbidden_actions:
                raise ValueError("Active PDF content")
            if "/OpenAction" in node:
                action = node["/OpenAction"]
                if isinstance(action, IndirectObject):
                    action = action.get_object()
                if isinstance(action, DictionaryObject):
                    if str(action.get("/S", "")) != "/GoTo":
                        raise ValueError("Active PDF OpenAction")
                elif not isinstance(action, ArrayObject):
                    raise ValueError("Invalid PDF OpenAction")
            stack.extend(node.values())
        elif isinstance(node, ArrayObject):
            stack.extend(node)


def validate_file(name, claimed_mime, content, category):
    if category not in RULES:
        raise DomainError(422, "FILE_CATEGORY", "Loại hồ sơ không hợp lệ")
    if (
        not name
        or len(name) > 200
        or any(c in name for c in "/\\")
        or any(unicodedata.category(c) in {"Cc", "Cf"} for c in name)
    ):
        raise DomainError(422, "FILE_NAME", "Tên file không hợp lệ")
    parts = name.strip().lower().split(".")
    ext = "." + parts[-1] if len(parts) > 1 else ""
    allowed, limit = RULES[category]
    if ext not in allowed or DANGEROUS.intersection(parts[1:]):
        raise DomainError(422, "FILE_TYPE", "Phần mở rộng không được phép cho hồ sơ này")
    if not 0 < len(content) <= limit:
        raise DomainError(422, "FILE_SIZE", f"File phải từ 1 byte đến {limit // MB} MB")
    expected = MIMES[ext]
    if claimed_mime not in {None, "", "application/octet-stream", expected} and not (
        ext == ".zip" and claimed_mime == "application/x-zip-compressed"
    ):
        raise DomainError(422, "FILE_MIME", "MIME khai báo không khớp định dạng file")
    try:
        if ext == ".pdf":
            inspect_pdf(content)
        elif ext in {".docx", ".zip"}:
            if not content.startswith(b"PK\x03\x04"):
                raise ValueError("Invalid ZIP signature")
            inspect_archive(content, docx=ext == ".docx")
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as picture:
                    if (
                        picture.format
                        != {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}[ext]
                    ):
                        raise ValueError("Image signature mismatch")
                    picture.verify()
                with Image.open(io.BytesIO(content)) as picture:
                    picture.load()
    except Exception as exc:
        raise DomainError(
            422,
            "FILE_CONTENT",
            "Nội dung file hỏng, sai định dạng, mã hóa hoặc có thành phần không được phép",
        ) from exc
    return expected
