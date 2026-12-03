"""Offline PaddleOCR 3.0 sidecar and client for scanned PDF pages."""

from __future__ import annotations

import json
import logging
import os
import socket
import struct
from pathlib import Path

from app.modules.ai.document import Block, PageCoverage, ParsedDocument
from app.modules.ai.normalization import prepare

log = logging.getLogger("datn.ai.ocr")

OCR_SOCKET = "/run/datn-ai/ocr.sock"
IN_HEADER = struct.Struct("!IQ")  # page_count (uint32), pdf_bytes_len (uint64)
OUT_HEADER = struct.Struct("!BI")  # status_code (0=ok, 1=err), payload_len (uint32)
MAX_OCR_PAGES = 50
MAX_PDF_BYTES = 25 * 1024 * 1024
OUTPUT_LIMIT = 16 * 1024**2


def merge_ocr_into_document(
    doc: ParsedDocument,
    ocr_pages: dict[int, list[dict]],
    *,
    exclude_quotes: bool = False,
) -> ParsedDocument:
    """Merge OCR lines into unassessed/low-text mixed PDF pages and recompute tokens/chunks."""
    if not doc.pages or not ocr_pages:
        return doc

    existing_ids = {b.id for b in doc.blocks}
    existing_texts_by_page: dict[int, set[str]] = {}
    for b in doc.blocks:
        if b.page is not None and b.text.strip():
            existing_texts_by_page.setdefault(b.page, set()).add(b.text.strip().casefold())
    ocr_applied_pages: set[int] = set()
    confidences: list[float] = []

    for page_num in sorted(ocr_pages):
        lines = ocr_pages[page_num]
        seen_texts = existing_texts_by_page.setdefault(page_num, set())
        added_for_page = 0
        for idx, item in enumerate(lines):
            text = (item.get("text") or "").strip()
            if not text:
                continue
            folded = text.casefold()
            if folded in seen_texts:
                continue
            seen_texts.add(folded)
            block_id = f"p{page_num}/ocr{idx}"
            while block_id in existing_ids:
                idx += 1
                block_id = f"p{page_num}/ocr{idx}"
            existing_ids.add(block_id)
            doc.blocks.append(Block(id=block_id, text=text, page=page_num))
            added_for_page += 1
            if item.get("confidence") is not None:
                confidences.append(float(item["confidence"]))
        if added_for_page > 0:
            ocr_applied_pages.add(page_num)

    if not ocr_applied_pages:
        return doc

    new_pages: list[PageCoverage] = []
    for p in doc.pages:
        if p.page in ocr_applied_pages and p.state == "unassessed":
            new_pages.append(PageCoverage(page=p.page, state="ocr"))
        else:
            new_pages.append(p)
    doc.pages = new_pages

    doc.warnings = [
        w
        for w in doc.warnings
        if not (w.startswith("PAGE_UNASSESSED:") and int(w.split(":", 1)[1]) in ocr_applied_pages)
    ]
    doc.warn(f"OCR_APPLIED:{len(ocr_applied_pages)}")

    counts = {state: 0 for state in ("extracted", "mixed", "ocr", "failed", "blank", "unassessed")}
    for p in doc.pages:
        counts[p.state] = counts.get(p.state, 0) + 1

    doc.coverage.update(
        total_pages=len(doc.pages),
        extracted_pages=counts["extracted"] + counts["mixed"] + counts["ocr"],
        mixed_pages=counts["mixed"],
        unassessed_pages=counts["unassessed"],
        failed_pages=counts["failed"],
        blank_pages=counts["blank"],
        ocr_pages=counts["ocr"],
    )
    if confidences:
        doc.coverage["ocr_avg_confidence_pct"] = round(
            sum(confidences) / len(confidences) * 100
        )

    uncertain = any(
        w.startswith(("LEGACY_FONT_UNCERTAIN:", "FONT_MAPPING_UNCERTAIN:", "UNSUPPORTED_"))
        for w in doc.warnings
    )
    doc.status = (
        "PARTIAL"
        if (counts["failed"] > 0 or counts["unassessed"] > 0 or counts["mixed"] > 0 or uncertain)
        else "COMPLETE"
    )

    # Re-run normalization, exclusions, and chunking with newly added OCR blocks.
    doc.tokens = []
    doc.exclusions = []
    doc.chunks = []
    doc.eligible_tokens = 0
    return prepare(doc, exclude_quotes)


class SocketOcrClient:
    """Client for calling the offline PaddleOCR 3.0 Unix socket service."""

    def __init__(self, socket_path: str = OCR_SOCKET, timeout: float = 120.0):
        self.socket_path = socket_path
        self.timeout = timeout

    def ocr_pdf_pages(self, content: bytes, pages: list[int]) -> dict[int, list[dict]]:
        target_pages = sorted({p for p in pages if p >= 1})[:MAX_OCR_PAGES]
        if not target_pages:
            return {}
        try:
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(self.timeout)
                client.connect(self.socket_path)
                with client.makefile("rb") as stream:
                    client.sendall(IN_HEADER.pack(len(target_pages), len(content)))
                    if target_pages:
                        client.sendall(struct.pack(f"!{len(target_pages)}I", *target_pages))
                    client.sendall(content)
                    header = stream.read(OUT_HEADER.size)
                    if len(header) != OUT_HEADER.size:
                        raise RuntimeError("OCR_UNAVAILABLE")
                    code, size = OUT_HEADER.unpack(header)
                    if size > OUTPUT_LIMIT:
                        raise RuntimeError("OCR_OUTPUT_LIMIT")
                    payload = stream.read(size)
                    if len(payload) != size:
                        raise RuntimeError("OCR_UNAVAILABLE")
        except OSError as exc:
            raise RuntimeError("OCR_UNAVAILABLE") from exc

        if code != 0:
            raise RuntimeError(payload.decode("utf-8", errors="ignore") or "OCR_FAILED")
        data = json.loads(payload.decode("utf-8"))
        return {int(k): v for k, v in data.get("pages", {}).items()}


def _build_paddle_ocr():
    from paddleocr import PaddleOCR

    try:
        return PaddleOCR(
            lang="vi",
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )
    except TypeError:
        return PaddleOCR(lang="vi")


def _extract_lines_from_result(result) -> list[dict]:
    lines: list[dict] = []
    if not result:
        return lines
    for entry in result:
        # PaddleOCR 3.x predict() yields dict-like or Result objects with rec_texts/rec_scores.
        rec_texts = None
        rec_scores = None
        if isinstance(entry, dict):
            rec_texts = entry.get("rec_texts")
            rec_scores = entry.get("rec_scores")
        elif hasattr(entry, "get"):
            rec_texts = entry.get("rec_texts")
            rec_scores = entry.get("rec_scores")
        elif hasattr(entry, "rec_texts"):
            rec_texts = getattr(entry, "rec_texts", None)
            rec_scores = getattr(entry, "rec_scores", None)

        if rec_texts is not None:
            scores = rec_scores or [None] * len(rec_texts)
            for text, score in zip(rec_texts, scores, strict=False):
                cleaned = str(text or "").strip()
                if cleaned:
                    lines.append(
                        {
                            "text": cleaned,
                            "confidence": float(score) if score is not None else None,
                        }
                    )
            continue

        # Fallback for PaddleOCR 2.x nested list format: [[[box, (text, conf)], ...]]
        if isinstance(entry, list):
            for item in entry:
                if (
                    isinstance(item, (list, tuple))
                    and len(item) >= 2
                    and isinstance(item[1], (list, tuple))
                    and len(item[1]) >= 1
                ):
                    cleaned = str(item[1][0] or "").strip()
                    conf = float(item[1][1]) if len(item[1]) >= 2 and item[1][1] is not None else None
                    if cleaned:
                        lines.append({"text": cleaned, "confidence": conf})
    return lines


def _run_ocr_on_pdf(ocr_engine, pdf_bytes: bytes, page_numbers: list[int]) -> dict[str, list[dict]]:
    import numpy as np
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(pdf_bytes)
    results: dict[str, list[dict]] = {}
    try:
        total = len(pdf)
        for page_num in page_numbers[:MAX_OCR_PAGES]:
            if not 1 <= page_num <= total:
                continue
            page = pdf[page_num - 1]
            bitmap = page.render(scale=2.0)  # ~144 DPI
            pil_image = bitmap.to_pil().convert("RGB")
            img_array = np.array(pil_image)
            if hasattr(ocr_engine, "predict"):
                raw = ocr_engine.predict(img_array)
            else:
                raw = ocr_engine.ocr(img_array)
            lines = _extract_lines_from_result(raw)
            if lines:
                results[str(page_num)] = lines
    finally:
        pdf.close()
    return results


def _handle_client(client: socket.socket, ocr_engine) -> None:
    client.settimeout(10)
    with client.makefile("rb") as stream:
        header = stream.read(IN_HEADER.size)
        if len(header) != IN_HEADER.size:
            return
        page_count, pdf_size = IN_HEADER.unpack(header)
        if page_count > MAX_OCR_PAGES or not 0 < pdf_size <= MAX_PDF_BYTES:
            return
        pages_bytes = stream.read(page_count * 4) if page_count else b""
        if len(pages_bytes) != page_count * 4:
            return
        page_numbers = list(struct.unpack(f"!{page_count}I", pages_bytes)) if page_count else []
        pdf_bytes = stream.read(pdf_size)
        if len(pdf_bytes) != pdf_size:
            return

    try:
        pages_result = _run_ocr_on_pdf(ocr_engine, pdf_bytes, page_numbers)
        payload = json.dumps({"engine": "paddleocr-3.0", "pages": pages_result}).encode("utf-8")
        code = 0
    except Exception as exc:
        log.exception("OCR processing error")
        payload = str(exc)[:200].encode("utf-8")
        code = 1

    if len(payload) > OUTPUT_LIMIT:
        code = 1
        payload = b"OCR_OUTPUT_LIMIT"

    client.settimeout(10)
    client.sendall(OUT_HEADER.pack(code, len(payload)))
    client.sendall(payload)


def serve(socket_path: str = OCR_SOCKET) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    baked_paddlex = Path("/opt/paddlex/.paddlex")
    tmp_paddlex = Path("/tmp/.paddlex")
    if baked_paddlex.exists() and not tmp_paddlex.exists():
        tmp_paddlex.symlink_to(baked_paddlex)
    log.info("Loading PaddleOCR 3.0 (vi)...")
    ocr_engine = _build_paddle_ocr()
    log.info("PaddleOCR 3.0 ready. Listening on %s", socket_path)

    sock_file = Path(socket_path)
    sock_file.parent.mkdir(parents=True, exist_ok=True)
    sock_file.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(socket_path)
        os.chmod(socket_path, 0o666)
        server.listen(8)
        while True:
            client, _ = server.accept()
            with client:
                _handle_client(client, ocr_engine)


if __name__ == "__main__":
    serve()
