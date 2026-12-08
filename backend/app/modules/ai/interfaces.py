"""Phase 1 pipeline boundaries. Concrete retrieval and scoring belong to Phase 4."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

from app.modules.ai.document import DocumentParser, ParsedDocument

__all__ = [
    "Candidate",
    "CandidateResult",
    "CandidateRetriever",
    "DocumentParser",
    "ExplanationProvider",
    "Match",
    "ScoreSummary",
    "SimilarityMatcher",
    "SimilarityScorer",
]


@dataclass(frozen=True)
class Candidate:
    target_chunk: int
    source_document_id: UUID
    source_index_revision: int
    source_chunk: int


@dataclass(frozen=True)
class CandidateResult:
    snapshot_id: UUID
    candidates: Sequence[Candidate]
    eligible_sources: int
    checked_sources: int
    truncated: bool


@dataclass(frozen=True)
class Match:
    candidate: Candidate
    kind: Literal["EXACT", "NEAR_EXACT", "SEMANTIC"]
    # Only verified positions count. Alignment gaps are separate intervals.
    target_intervals: Sequence[tuple[int, int]]
    source_intervals: Sequence[tuple[int, int]]
    alignment_score: float


@dataclass(frozen=True)
class ScoreSummary:
    eligible: int
    lexical_matched: int
    semantic_only_matched: int | None
    lexical_percent: float | None
    semantic_only_percent: float | None


class CandidateRetriever(Protocol):
    def retrieve(
        self, target: ParsedDocument, snapshot_id: UUID, config_hash: str
    ) -> CandidateResult: ...


class SimilarityMatcher(Protocol):
    def match(self, target: ParsedDocument, candidates: CandidateResult) -> Sequence[Match]: ...


class SimilarityScorer(Protocol):
    def score(
        self, target: ParsedDocument, matches: Sequence[Match], stage_status: Mapping[str, str]
    ) -> ScoreSummary: ...


class ExplanationProvider(Protocol):
    def explain(
        self, report_summary: ScoreSummary, approved_payload: Mapping[str, str | int | float | None]
    ) -> str: ...
