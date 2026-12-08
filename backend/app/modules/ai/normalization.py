"""Canonical positions shared by accented/unaccented channels and overlapping chunks."""

import re
import unicodedata as ud

from app.modules.ai.document import Block, Chunk, Exclusion, ParsedDocument, ParserError, Token

MAX_TOKENS = 250_000
INVISIBLE = frozenset("\ufeff\u200b\u200c\u200d\u2060\u00ad")
CITATION = re.compile(r"“[^“”\n]{1,2000}”(?=\s{0,8}\[\d{1,3}\])")
FRONT_HEADINGS = {"mục lục", "lời cam đoan", "lời cảm ơn", "tài liệu tham khảo"}


def canonical_tokens(block: Block, doc: ParsedDocument):
    start = None
    end = 0
    chars = []
    scripts = set()
    text = block.text
    for i, char in enumerate(text + " "):
        if char in INVISIBLE:
            doc.warn("INVISIBLE_CHARACTER")
            continue
        # Join a discretionary hyphen at a line break, preserve ordinary hyphens.
        if (
            char in "\r\n"
            and start is not None
            and (text[i - 1 : i] == "\u00ad" or text[max(0, i - 2) : i] == "\u00ad\r")
        ):
            continue
        category = ud.category(char)[0]
        if category in "LN" or (category == "M" and start is not None):
            if start is None:
                start = i
            end = i + 1
            chars.append(char)
            script = ud.name(char, "").split(" ")[0]
            if script in {"LATIN", "GREEK", "CYRILLIC"}:
                scripts.add(script)
            continue
        if start is None:
            continue
        normalized = ud.normalize("NFC", ud.normalize("NFC", "".join(chars)).casefold())
        folded = "".join(c for c in ud.normalize("NFD", normalized) if not ud.combining(c))
        if len(scripts) > 1:
            doc.warn("MIXED_SCRIPT")
        yield Token(
            block=block.id,
            start=start,
            end=end,
            normalized=normalized,
            unaccented=folded.replace("đ", "d"),
        )
        start = None
        chars.clear()
        scripts.clear()


def chunk_run(doc: ParsedDocument, block: Block, start: int, end: int) -> None:
    while start < end:
        stop = min(start + 200, end)
        if stop < end:
            for pos in range(stop, start + 150, -1):
                gap = block.text[doc.tokens[pos - 1].end : doc.tokens[pos].start]
                if any(char in ".!?。！？\n" for char in gap):
                    stop = pos
                    break
        doc.chunks.append(Chunk(block=block.id, start=start, end=stop))
        if stop == end:
            break
        start = stop - 50


def prepare(doc: ParsedDocument, exclude_citations: bool = False) -> ParsedDocument:
    in_references = False
    for block in doc.blocks:
        first = len(doc.tokens)
        for token in canonical_tokens(block, doc):
            if len(doc.tokens) >= MAX_TOKENS:
                raise ParserError("TOKEN_LIMIT")
            doc.tokens.append(token)
        last = len(doc.tokens)
        title = ud.normalize("NFC", block.text.strip().casefold())
        if block.kind == "heading":
            in_references = title == "tài liệu tham khảo"
        reason = None
        if block.kind in {"header", "footer", "toc", "source_code"}:
            reason = block.kind
        elif block.kind == "heading" and title in FRONT_HEADINGS:
            reason = "front_or_reference_heading"
        elif in_references and block.kind == "reference":
            reason = "reference_entry"
        spans = [(0, len(block.text), reason)] if reason else []
        if exclude_citations and not reason:
            spans = [(m.start(), m.end(), "quoted_citation") for m in CITATION.finditer(block.text)]
        cursor = first
        for char_start, char_end, label in spans:
            pos = cursor
            while pos < last and doc.tokens[pos].end <= char_start:
                pos += 1
            limit = pos
            while limit < last and doc.tokens[limit].start < char_end:
                limit += 1
            chunk_run(doc, block, cursor, pos)
            doc.exclusions.append(
                Exclusion(
                    block=block.id,
                    start=char_start,
                    end=char_end,
                    reason=label,
                    token_start=pos,
                    token_end=limit,
                )
            )
            cursor = limit
        chunk_run(doc, block, cursor, last)
    excluded = sum(s.token_end - s.token_start for s in doc.exclusions)
    doc.eligible_tokens = len(doc.tokens) - excluded
    doc.coverage.update(
        extracted_tokens=len(doc.tokens),
        excluded_tokens=excluded,
        eligible_tokens=doc.eligible_tokens,
    )
    if not doc.eligible_tokens:
        doc.status = "PARTIAL"
        doc.warn("NO_ELIGIBLE_TEXT" if doc.tokens else "NO_EXTRACTABLE_TEXT")
    return doc
