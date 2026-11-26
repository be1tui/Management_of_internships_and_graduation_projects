"""Phase 2 contracts. All character spans are block-local Unicode code points."""

from itertools import groupby
from typing import Literal, Protocol

from pydantic import BaseModel, Field


class ParserError(ValueError):
    """Safe error code suitable for crossing the sandbox boundary."""


class Block(BaseModel):
    id: str
    text: str
    page: int | None = None
    kind: str = "paragraph"
    # Coordinates are text origins, never inferred glyph bounding boxes.
    origin: tuple[float, float] | None = None


class Token(BaseModel):
    block: str
    start: int
    end: int
    normalized: str
    unaccented: str


class Exclusion(BaseModel):
    block: str
    start: int
    end: int
    reason: str
    token_start: int
    token_end: int


class Chunk(BaseModel):
    block: str
    start: int
    end: int


class PageCoverage(BaseModel):
    page: int
    state: Literal["extracted", "mixed", "ocr", "failed", "blank", "unassessed"]


class ParsedDocument(BaseModel):
    parser_revision: str
    tokenizer_revision: str = "unicode-orthographic-v1"
    normalization_revision: str = "vi-nfc-v1"
    chunk_revision: str = "block-200-overlap50-v1"
    policy_revision: str = "qa-conservative-v1"
    status: Literal["COMPLETE", "PARTIAL"] = "COMPLETE"
    blocks: list[Block] = Field(default_factory=list)
    pages: list[PageCoverage] | None = None
    coverage: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    tokens: list[Token] = Field(default_factory=list)
    exclusions: list[Exclusion] = Field(default_factory=list)
    chunks: list[Chunk] = Field(default_factory=list)
    eligible_tokens: int = 0

    def warn(self, code: str) -> None:
        if code not in self.warnings:
            self.warnings.append(code)

    def original_spans(self, start: int, end: int) -> list[tuple[str, int, int]]:
        """Map one contiguous global token range to original block-local intervals."""
        if not 0 <= start < end <= len(self.tokens):
            raise ValueError("Invalid token span")
        spans = []
        for block, grouped in groupby(self.tokens[start:end], key=lambda token: token.block):
            tokens = list(grouped)
            spans.append((block, tokens[0].start, tokens[-1].end))
        return spans


class DocumentParser(Protocol):
    def parse(self, content: bytes, mime_type: str) -> ParsedDocument: ...
