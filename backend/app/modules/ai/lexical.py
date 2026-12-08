"""Deterministic lexical retrieval and evidence over one authorized corpus snapshot."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from hashlib import blake2b
from itertools import groupby
from types import MappingProxyType
from uuid import UUID

from app.modules.ai.document import ParsedDocument
from app.modules.ai.interfaces import ScoreSummary

REVISION = "lexical-v1"
EXACT_MIN = 8
NEAR_MIN = 12
MIN_MATCHED = 10
CHUNK_LIMIT = 50
SOURCE_LIMIT = 20
PAIR_LIMIT = 10_000
POSTING_LIMIT = 50_000
DIAGONAL_LIMIT = 3
NGRAM = 5
WINDOW = 4
BAND = 8


@dataclass(frozen=True)
class Source:
    document_id: UUID
    index_revision: int
    document: ParsedDocument


@dataclass(frozen=True)
class Evidence:
    document_id: UUID
    index_revision: int
    kind: str
    target_span: tuple[int, int]
    source_span: tuple[int, int]
    positions: tuple[tuple[int, int], ...]
    edits: int = 0

    @property
    def target_intervals(self):
        return intervals(a for a, _ in self.positions)

    @property
    def source_intervals(self):
        return intervals(b for _, b in self.positions)


@dataclass(frozen=True)
class LexicalResult:
    score: ScoreSummary
    matches: tuple[Evidence, ...]
    ranked_sources: tuple[UUID, ...]
    status: str
    warnings: tuple[str, ...]
    pairs_total: int
    pairs_checked: int

    @property
    def retrieved_sources(self):
        return frozenset(self.ranked_sources)


def intervals(positions):
    ordered = sorted(set(positions))
    return tuple(
        (run[0], run[-1] + 1)
        for _, group in groupby(enumerate(ordered), key=lambda pair: pair[1] - pair[0])
        if (run := [position for _, position in group])
    )


def fingerprint(tokens):
    digest = blake2b(digest_size=8)
    for token in tokens:
        encoded = token.encode("utf-8")
        digest.update(len(encoded).to_bytes(4, "big"))
        digest.update(encoded)
    return int.from_bytes(digest.digest(), "big")


def winnow(tokens, start, end):
    hashes = [fingerprint(tokens[i : i + NGRAM]) for i in range(start, end - NGRAM + 1)]
    if len(hashes) < WINDOW:
        return tuple((value, start + i) for i, value in enumerate(hashes))
    minima = deque()
    selected = []
    for i, value in enumerate(hashes):
        while minima and hashes[minima[-1]] >= value:
            minima.pop()
        minima.append(i)
        if minima[0] <= i - WINDOW:
            minima.popleft()
        if i >= WINDOW - 1 and (not selected or selected[-1][1] != start + minima[0]):
            selected.append((hashes[minima[0]], start + minima[0]))
    return tuple(selected)


def signed_fingerprint(unsigned):
    return unsigned if unsigned < 2**63 else unsigned - 2**64


class Indexed:
    def __init__(self, document):
        self.doc = document
        self.accented = tuple(t.normalized for t in document.tokens)
        self.folded = tuple(t.unaccented for t in document.tokens)
        self.chunks = tuple((c.start, c.end) for c in document.chunks)
        self.runs = []
        self.hashes = []
        for chunk in document.chunks:
            if self.runs and self.runs[-1][0] == chunk.block and chunk.start < self.runs[-1][2]:
                block, start, _ = self.runs[-1]
                self.runs[-1] = (block, start, chunk.end)
            else:
                self.runs.append((chunk.block, chunk.start, chunk.end))
            keys = defaultdict(list)
            for channel, tokens in enumerate((self.accented, self.folded)):
                for value, position in winnow(tokens, chunk.start, chunk.end):
                    keys[channel, value].append(position)
            self.hashes.append(dict(keys))
        self.bounds = {}
        for _, start, end in self.runs:
            bound = (start, end)
            self.bounds.update(dict.fromkeys(range(start, end), bound))


class CorpusIndex:
    def __init__(self, snapshot_id: UUID, sources: list[Source]):
        self.snapshot_id = snapshot_id
        self.sources = MappingProxyType(
            {s.document_id: s for s in sorted(sources, key=lambda s: s.document_id)}
        )
        if len(self.sources) != len(sources):
            raise ValueError("Duplicate source ID")
        postings = defaultdict(list)
        self.indexes = {}
        for source in self.sources.values():
            if source.document.status != "COMPLETE":
                raise ValueError("Snapshot source must have a complete published index")
            indexed = Indexed(source.document)
            self.indexes[source.document_id] = indexed
            for index, keys in enumerate(indexed.hashes):
                for key in keys:
                    postings[key].append((source.document_id, index))
        self.postings = dict(postings)

    def candidates(self, target):
        rows, total = [], 0
        ranking = Counter()
        truncated = False
        for target_chunk, keys in enumerate(target.hashes):
            hits = Counter()
            remaining = POSTING_LIMIT
            for key in sorted(keys):
                postings = self.postings.get(key, ())
                if len(postings) > remaining:
                    truncated = True
                hits.update(postings[:remaining])
                remaining -= min(len(postings), remaining)
                if not remaining:
                    truncated = True
                    break
            total += len(hits)
            if len(rows) == PAIR_LIMIT:
                continue
            used = set()
            accepted = 0
            for (source_id, source_chunk), shared in sorted(
                hits.items(), key=lambda row: (-row[1], row[0][0], row[0][1])
            ):
                if source_id not in used and len(used) >= SOURCE_LIMIT:
                    continue
                used.add(source_id)
                rows.append((target_chunk, source_id, source_chunk))
                ranking[source_id] = max(ranking[source_id], shared)
                accepted += 1
                if accepted == CHUNK_LIMIT or len(rows) == PAIR_LIMIT:
                    break
        if truncated or total > len(rows):
            truncated = True
        return rows, total, truncated, tuple(sorted(ranking, key=lambda key: (-ranking[key], key)))

    def check(self, target: ParsedDocument) -> LexicalResult:
        if not target.eligible_tokens or not self.sources or not self.postings:
            code = (
                "INSUFFICIENT_CORPUS"
                if target.eligible_tokens
                else ("NO_ELIGIBLE_TEXT" if target.tokens else "NO_EXTRACTABLE_TEXT")
            )
            return LexicalResult(
                score(target, (), computed=False), (), (), "PARTIAL", (code,), 0, 0
            )
        indexed = Indexed(target)
        candidates, total, truncated, ranked_sources = self.candidates(indexed)
        matches = set()
        seen_anchors = set()
        for target_chunk, source_id, source_chunk in candidates:
            source = self.sources[source_id]
            matches.update(
                verify_pair(
                    indexed,
                    self.indexes[source_id],
                    target_chunk,
                    source_chunk,
                    source,
                    seen_anchors,
                )
            )
        # Full canonical position pairs are retained. Exact evidence wins where near
        # provides the same alignment, but distinct near positions remain usable.
        exact = defaultdict(set)
        for match in matches:
            if match.kind == "EXACT":
                exact[match.document_id].update(match.positions)
        matches = tuple(
            sorted(
                (
                    m
                    for m in matches
                    if m.kind == "EXACT" or not exact[m.document_id].issuperset(m.positions)
                ),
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
        warnings = []
        if truncated:
            warnings.append("CANDIDATE_BUDGET")
        if target.status == "PARTIAL":
            warnings.append("PARTIAL_EXTRACTION")
        return LexicalResult(
            score(target, matches),
            matches,
            ranked_sources,
            "PARTIAL" if warnings else "SUCCEEDED",
            tuple(warnings),
            total,
            len(candidates),
        )


def matching_anchors(target, source, target_chunk, source_chunk):
    a, b = target.hashes[target_chunk], source.hashes[source_chunk]
    for key in a.keys() & b.keys():
        channel, _ = key
        for i in a[key]:
            for j in b[key]:
                yield channel, i, j


def extend_exact(target, source, i, j):
    a, b = target.accented, source.accented
    if a[i : i + NGRAM] != b[j : j + NGRAM]:
        return None
    lo_a, hi_a = target.bounds[i]
    lo_b, hi_b = source.bounds[j]
    start_a, start_b = i, j
    while start_a > lo_a and start_b > lo_b and a[start_a - 1] == b[start_b - 1]:
        start_a -= 1
        start_b -= 1
    end_a, end_b = i + NGRAM, j + NGRAM
    while end_a < hi_a and end_b < hi_b and a[end_a] == b[end_b]:
        end_a += 1
        end_b += 1
    return (start_a, end_a), (start_b, end_b)


def verify_pair(target, indexed, ti, si, source, seen):
    diagonals = Counter()
    exact_positions = set()
    ta, tz = target.chunks[ti]
    sa, sz = indexed.chunks[si]
    for channel, i, j in matching_anchors(target, indexed, ti, si):
        if channel == 1 and target.folded[i : i + NGRAM] == indexed.folded[j : j + NGRAM]:
            diagonals[j - i] += 1
        if channel != 0:
            continue
        key = (source.document_id, i, j)
        if key in seen:
            continue
        span = extend_exact(target, indexed, i, j)
        if span is None or span[0][1] - span[0][0] < EXACT_MIN:
            seen.add(key)
            continue
        a, b = span
        positions = tuple(zip(range(*a), range(*b), strict=True))
        seen.update((source.document_id, x, y) for x, y in positions)
        if a[0] <= ta and a[1] >= tz and b[0] <= sa and b[1] >= sz:
            exact_positions.update(positions)
        yield Evidence(source.document_id, source.index_revision, "EXACT", a, b, positions)
    for diagonal, _ in sorted(diagonals.items(), key=lambda row: (-row[1], row[0]))[
        :DIAGONAL_LIMIT
    ]:
        if diagonal == sa - ta and target.accented[ta:tz] == indexed.accented[sa:sz]:
            continue
        if all((i, i + diagonal) in exact_positions for i in range(ta, tz)):
            continue
        local = align(target.folded, indexed.folded, (ta, tz), (sa, sz), diagonal)
        if local is not None:
            a, b, pairs, edits = local
            yield Evidence(
                source.document_id, source.index_revision, "NEAR_EXACT", a, b, pairs, edits
            )


def align(a, b, left, right, diagonal):
    """Banded Smith-Waterman with explicit backtrace. Count only equal pairs."""
    ta, tz = left
    sa, sz = right
    cells = {}
    best_key = (0, 0, 0, 0)
    best = None
    for i in range(ta, tz):
        for j in range(max(sa, i + diagonal - BAND), min(sz, i + diagonal + BAND + 1)):
            equal = a[i] == b[j]
            up = cells.get((i - 1, j), (0, 0, 0, 0, 0))
            side = cells.get((i, j - 1), (0, 0, 0, 0, 0))
            corner = cells.get((i - 1, j - 1), (0, 0, 0, 0, 0))
            moves = [(corner[0] + (2 if equal else -1), corner[1] + equal, 1, 0, 0)]
            if up[3] != 2 or up[4] < 3:
                moves.append((up[0] - 2, up[1], 2, 2, up[4] + 1 if up[3] == 2 else 1))
            if side[3] != 3 or side[4] < 3:
                moves.append((side[0] - 2, side[1], 3, 3, side[4] + 1 if side[3] == 3 else 1))
            selected = max(moves, key=lambda m: (m[0], m[1], -m[2]))
            if selected[0] <= 0:
                continue
            cells[i, j] = selected
            key = (selected[0], selected[1], -i, -j)
            if key > best_key:
                best_key, best = key, (i, j)
    if best is None:
        return None
    i, j = best
    end_a, end_b = i + 1, j + 1
    pairs, edits = [], 0
    while (cell := cells.get((i, j))) is not None:
        move = cell[2]
        if move == 1 and a[i] == b[j]:
            pairs.append((i, j))
        else:
            edits += 1
        i -= move != 3
        j -= move != 2
    start_a, start_b = i + 1, j + 1
    length_a, length_b = end_a - start_a, end_b - start_b
    if min(length_a, length_b) < NEAR_MIN or len(pairs) < MIN_MATCHED:
        return None
    if 5 * edits > max(length_a, length_b):
        return None
    return (start_a, end_a), (start_b, end_b), tuple(reversed(pairs)), edits


def score(target, matches, computed=True):
    eligible = {pos for chunk in target.chunks for pos in range(chunk.start, chunk.end)}
    if len(eligible) != target.eligible_tokens:
        raise ValueError("Inconsistent eligible token coverage")
    positions = {pos for match in matches for pos, _ in match.positions}
    if not positions <= eligible:
        raise ValueError("Match outside eligible text")
    return ScoreSummary(
        len(eligible),
        len(positions),
        None,
        100 * len(positions) / len(eligible) if eligible and computed else None,
        None,
    )
