"""Bounded PostgreSQL candidate loading. Alignment executes outside the DB transaction."""

import json
from dataclasses import dataclass, replace
from itertools import groupby
from time import monotonic
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.ai.corpus import Corpus
from app.modules.ai.document import Chunk, ParsedDocument, Token
from app.modules.ai.lexical import (
    CHUNK_LIMIT,
    PAIR_LIMIT,
    SOURCE_LIMIT,
    Indexed,
    LexicalResult,
    Source,
    score,
    signed_fingerprint,
    verify_pair,
)

QUERY = text("""
    WITH lookup AS (
        SELECT CAST(pair->>0 AS integer) AS target_chunk,CAST(pair->>1 AS bigint) AS fingerprint
        FROM jsonb_array_elements(CAST(:lookup AS jsonb)) AS entry(pair)
    ), eligible AS MATERIALIZED (
        SELECT c.document_id,c.index_revision,c.chunk_index,c.fingerprints
        FROM ai.snapshot_members m
        JOIN ai.document_chunks c USING (document_id,index_revision)
        WHERE m.snapshot_id=:id AND c.fingerprints && CAST(:keys AS bigint[])
    ), overlap AS (
        SELECT l.target_chunk,e.document_id,e.index_revision,e.chunk_index,count(*) AS shared
        FROM eligible e CROSS JOIN LATERAL unnest(e.fingerprints) AS fp(hash)
        JOIN lookup l ON l.fingerprint=fp.hash
        GROUP BY l.target_chunk,e.document_id,e.index_revision,e.chunk_index
    ), ranked AS (
        SELECT overlap.*,row_number() OVER (
            PARTITION BY target_chunk ORDER BY shared DESC,document_id,chunk_index
        ) AS rank
        FROM overlap
    )
    SELECT r.target_chunk,r.document_id,r.index_revision,r.chunk_index,r.shared,
           c.token_start,c.normalized_text,c.unaccented_text,c.token_mapping
    FROM ranked r JOIN ai.document_chunks c USING(document_id,index_revision,chunk_index)
    WHERE r.rank<=:limit ORDER BY r.target_chunk,r.rank
""")
BATCH_CHUNKS = 64


@dataclass(frozen=True)
class Batch:
    snapshot_id: UUID
    target: Indexed
    candidates: tuple
    ready: bool
    incomplete: bool
    truncated: bool
    searched: bool


def load_candidates(corpus: Corpus, target_id: UUID, snapshot_id: UUID, indexed: Indexed) -> Batch:
    """Load using a short transaction, after fingerprinting the target outside it."""
    members = corpus.member_ids(target_id, snapshot_id)
    pending, failed = corpus.db.execute(
        text("""
        SELECT pending_count,failed_count FROM ai.corpus_snapshots WHERE id=:id
    """),
        {"id": snapshot_id},
    ).one()
    ready = bool(members) and corpus.db.scalar(
        text("""
        SELECT EXISTS(SELECT 1 FROM ai.snapshot_members m
            JOIN ai.document_chunks c USING(document_id,index_revision)
            WHERE m.snapshot_id=:id AND cardinality(c.fingerprints)>0)
    """),
        {"id": snapshot_id},
    )
    candidates = []
    truncated = False
    searched = False
    deadline = monotonic() + 5
    # Budget covers each DB candidate batch and the total output materialization.
    for offset in range(0, len(indexed.hashes), BATCH_CHUNKS) if ready else ():
        lookup = [
            (chunk, key)
            for chunk, fingerprints in enumerate(
                indexed.hashes[offset : offset + BATCH_CHUNKS], offset
            )
            for key in sorted({signed_fingerprint(unsigned) for _, unsigned in fingerprints})
        ]
        if not lookup:
            continue
        remaining_ms = int(1000 * (deadline - monotonic()))
        if remaining_ms <= 0:
            truncated = True
            break
        try:
            with corpus.db.begin_nested():
                corpus.db.execute(
                    text("SELECT set_config('statement_timeout', :timeout, true)"),
                    {"timeout": f"{remaining_ms}ms"},
                )
                result = (
                    corpus.db.execute(
                        QUERY,
                        {
                            "id": snapshot_id,
                            "lookup": json.dumps(lookup),
                            "keys": sorted({key for _, key in lookup}),
                            "limit": CHUNK_LIMIT + 1,
                        },
                    )
                    .mappings()
                    .all()
                )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) != "57014":
                raise
            truncated = True
            break
        searched = True
        for target_chunk, group in groupby(result, key=lambda row: row["target_chunk"]):
            rows = list(group)
            truncated |= len(rows) > CHUNK_LIMIT
            used = set()
            for row in rows[:CHUNK_LIMIT]:
                source = row["document_id"]
                if source not in used and len(used) == SOURCE_LIMIT:
                    truncated = True
                    continue
                if len(candidates) == PAIR_LIMIT:
                    break
                used.add(source)
                candidates.append((target_chunk, dict(row)))
        if len(candidates) >= PAIR_LIMIT:
            truncated = True
            break
    return Batch(
        snapshot_id,
        indexed,
        tuple(candidates),
        bool(ready),
        bool(pending or failed),
        truncated,
        searched,
    )


def load_semantic_chunks(
    corpus: Corpus, target_id: UUID, snapshot_id: UUID, limit: int = 400
) -> tuple[list[dict], bool]:
    """Load bounded source chunks in snapshot_id for semantic retrieval (no 5-gram overlap needed)."""
    corpus.member_ids(target_id, snapshot_id)
    try:
        with corpus.db.begin_nested():
            corpus.db.execute(
                text("SELECT set_config('statement_timeout', :timeout, true)"),
                {"timeout": "3000ms"},
            )
            rows = (
                corpus.db.execute(
                    text("""
                    SELECT c.document_id, c.index_revision, c.chunk_index, c.token_start,
                           c.token_end, c.original_text, c.normalized_text, c.unaccented_text
                    FROM ai.snapshot_members m
                    JOIN ai.document_chunks c USING (document_id, index_revision)
                    WHERE m.snapshot_id = :id
                    ORDER BY c.document_id, c.chunk_index
                    LIMIT :limit
                """),
                    {"id": snapshot_id, "limit": limit + 1},
                )
                .mappings()
                .all()
            )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != "57014":
            raise
        return [], True
    truncated = len(rows) > limit
    return [dict(r) for r in rows[:limit]], truncated


def check_batch(batch: Batch) -> LexicalResult:
    target = batch.target
    if not target.doc.eligible_tokens or not batch.ready:
        code = (
            "INSUFFICIENT_CORPUS"
            if target.doc.eligible_tokens
            else ("NO_ELIGIBLE_TEXT" if target.doc.tokens else "NO_EXTRACTABLE_TEXT")
        )
        return LexicalResult(
            score(target.doc, (), computed=False), (), (), "PARTIAL", (code,), 0, 0
        )
    if batch.truncated and not batch.searched:
        return LexicalResult(
            score(target.doc, (), computed=False), (), (), "PARTIAL", ("CANDIDATE_BUDGET",), 0, 0
        )
    matches = set()
    rank = {}
    for index, row in batch.candidates:
        doc_id = row["document_id"]
        rank[doc_id] = max(rank.get(doc_id, 0), row["shared"])
        tokens = [
            Token(block="source", start=start, end=end, normalized=normal, unaccented=plain)
            for (start, end), normal, plain in zip(
                row["token_mapping"],
                row["normalized_text"].split(),
                row["unaccented_text"].split(),
                strict=True,
            )
        ]
        document = ParsedDocument(
            parser_revision="published-chunk",
            tokens=tokens,
            eligible_tokens=len(tokens),
            chunks=[Chunk(block="source", start=0, end=len(tokens))],
        )
        source = Source(doc_id, row["index_revision"], document)
        for match in verify_pair(target, Indexed(document), index, 0, source, set()):
            offset = row["token_start"]
            matches.add(
                replace(
                    match,
                    source_span=tuple(pos + offset for pos in match.source_span),
                    positions=tuple((a, b + offset) for a, b in match.positions),
                )
            )
    ordered = tuple(
        sorted(
            matches,
            key=lambda m: (
                m.target_span,
                m.kind,
                m.document_id,
                m.source_span,
                m.positions,
                m.edits,
            ),
        )
    )
    exact_pairs = {}
    for match in ordered:
        if match.kind == "EXACT":
            exact_pairs.setdefault(match.document_id, set()).update(match.positions)
    ordered = tuple(
        m
        for m in ordered
        if m.kind == "EXACT" or not exact_pairs.get(m.document_id, set()).issuperset(m.positions)
    )
    warnings = tuple(
        code
        for condition, code in (
            (batch.incomplete, "INCOMPLETE_CORPUS"),
            (batch.truncated, "CANDIDATE_BUDGET"),
            (target.doc.status == "PARTIAL", "PARTIAL_EXTRACTION"),
        )
        if condition
    )
    observed = len(batch.candidates)
    return LexicalResult(
        score(target.doc, ordered),
        ordered,
        tuple(sorted(rank, key=lambda key: (-rank[key], key))),
        "PARTIAL" if warnings else "SUCCEEDED",
        warnings,
        observed,
        observed,
    )
