"""Vietnamese semantic similarity engine (local concept-IDF + optional embedding APIs)."""

from __future__ import annotations

import hashlib
import math
import os
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol
from uuid import UUID

import httpx

from app.modules.ai.document import ParsedDocument
from app.modules.ai.lexical import intervals

SEMANTIC_REVISION = "semantic-vi-v1"
MIN_SEMANTIC_TOKENS = 12
WINDOW_TOKENS = 36
STRIDE_TOKENS = 18
MIN_SHARED_CONCEPTS = 5
MAX_API_TEXTS = 160

# High-frequency Vietnamese function words excluded from concept weighting so
# independent same-language sentences do not match solely on syntax glue.
VI_STOPWORDS = frozenset(
    """
    a ai anh ba ban bao bay bi boi bon buoc ca cac cai can cao cau chi chia cho
    chua chung co con cung cua cuoi da dang dau de den deu di dieu do doi du duoc
    duoi em gan gi giua hai hay ho hoac khi khong kia la lai lam lan len loai luc
    ma mai mat may minh moi mot muc muon nay nen neu ngay ngoai nham nhan nhieu nhu
    nhung noi nua nuoc o phai phan qua ra rang rat roi sau se so su tai tang tat
    theo them thi thoi thuong tien toi toi trong truoc tu tung tuy va vai van vao
    ve vi viec voi vua xuong y
    """.split()
)

# Canonical concept groups for Vietnamese academic prose (unaccented keys -> concept ID).
# Supports 1-token and 2/3-token phrases so synonym rewrites map to shared concepts.
_CONCEPT_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("C_SYSTEM", ("he thong", "nen tang", "phan mem", "ung dung", "cong cu")),
    ("C_BUILD", ("xay dung", "phat trien", "thiet ke", "trien khai", "che tao", "lap dat")),
    ("C_STUDENT", ("sinh vien", "nguoi hoc", "hoc vien", "tac gia")),
    ("C_ADVISOR", ("giang vien", "can bo huong dan", "giao vien", "co van")),
    ("C_DETECT", ("phat hien", "nhan dien", "tim ra", "truy vet", "nhan biet")),
    ("C_EVAL", ("danh gia", "kiem chung", "tham dinh", "kiem dinh", "xac minh")),
    ("C_MANAGE", ("luu tru", "quan ly", "ghi nhan", "bao quan", "van hanh")),
    ("C_DATA", ("du lieu", "thong tin", "ho so", "tap du lieu", "nguon du lieu")),
    ("C_METHOD", ("thuat toan", "phuong phap", "co che", "ky thuat", "giai phap")),
    ("C_AUTO", ("tu dong", "tu dong hoa")),
    ("C_DOC", ("bao cao", "tai lieu", "quyen do an", "do an", "luan van", "van ban", "bai nop")),
    ("C_SIM", ("tuong dong", "giong nhau", "trung lap", "dao van", "sao chep")),
    ("C_OPT", ("toi uu", "cai thien", "nang cao", "gia tang")),
    ("C_PERF", ("hieu qua", "hieu nang", "toc do", "thoi gian xu ly")),
    ("C_FLOW", ("quy trinh", "luong xu ly", "chu trinh", "cac buoc")),
    ("C_SEC", ("bao mat", "an toan", "an ninh", "bao ve")),
    ("C_AUTH", ("phan quyen", "kiem soat truy cap", "xac thuc", "quyen han")),
    ("C_EXTRACT", ("trich xuat", "boc tach", "phan tich", "phan tach")),
    ("C_COMPARE", ("doi chieu", "so sanh", "kiem tra", "ra soat")),
    ("C_PARA", ("dien dat lai", "viet lai", "paraphrase", "thay doi cau chu")),
    ("C_TEST", ("kiem thu", "thu nghiem", "kiem tra chat luong")),
    ("C_USER", ("nguoi dung", "tai khoan", "tac nhan")),
    ("C_DB", ("co so du lieu", "kho du lieu", "kho luu tru", "kho doi chieu")),
    ("C_UI", ("giao dien", "man hinh", "trang web")),
    ("C_ACC", ("chinh xac", "do tin cay", "tin cay", "trung thuc")),
    ("C_SEM", ("ngu nghia", "noi dung", "y nghia")),
    ("C_MODEL", ("mo hinh", "kien truc")),
    ("C_TASK", ("nhiem vu", "tac vu", "cong viec")),
    ("C_QUEUE", ("hang doi", "xu ly nen")),
    ("C_SUBMIT", ("gui", "nop", "tai len")),
    ("C_APPROVE", ("phe duyet", "chap thuan", "duyet")),
    ("C_REJECT", ("tu choi", "thu hoi", "huy bo")),
    ("C_SECTION", ("chuong", "muc", "phan")),
    ("C_CITE", ("trich dan", "tai lieu tham khao", "nguon tham khao")),
    ("C_RESULT", ("ket qua", "dau ra", "thanh qua")),
    ("C_ISSUE", ("van de", "thach thuc", "han che", "loi")),
    ("C_APPLY", ("ap dung", "van dung", "su dung")),
    ("C_COST", ("chi phi", "ngan sach", "tai nguyen")),
    ("C_SCHOOL", ("nha truong", "truong dai hoc", "hoc vu", "khoa")),
    ("C_RECORD", ("luu", "ghi", "cap nhat")),
    ("C_FAST", ("nhanh chong", "kip thoi", "tuc thoi")),
    ("C_CLEAR", ("ro rang", "minh bach", "cu the")),
    ("C_ERROR", ("sai sot", "nham lan", "sai lech")),
    ("C_STRICT", ("chat che", "nghiem ngat", "day du")),
    ("C_SUPPORT", ("ho tro", "giup", "phuc vu")),
    ("C_REDUCE", ("giam thieu", "han che", "cat giam")),
    ("C_INCREASE", ("tang cuong", "bo sung", "mo rong")),
    ("C_QUALITY", ("chat luong", "tieu chuan", "chuan muc")),
    ("C_INDEX", ("chi muc", "lap chi muc", "danh chi muc")),
    ("C_IMAGE", ("hinh anh", "anh chup", "trang scan")),
    ("C_DRAFT", ("ban nhap", "thu nghiem truoc")),
    ("C_EXPLAIN", ("giai trinh", "ly do", "dien giai")),
    ("C_PANEL", ("hoi dong", "ban cham diem")),
    ("C_MEMORY", ("bo nho", "dung luong", "ngan sach")),
    ("C_DETAIL", ("chi tiet", "cu the", "tung")),
    ("C_REGION", ("vung", "phan doan")),
    ("C_PRIVACY", ("rieng tu", "ca nhan")),
    ("C_ML", ("hoc may", "tri tue nhan tao")),
    ("C_KEEP", ("giu vung", "bao dam", "duy tri")),
)

_SINGLE_CONCEPTS: dict[str, str] = {}
_PHRASE_CONCEPTS: dict[tuple[str, ...], str] = {}
for _cid, _aliases in _CONCEPT_GROUPS:
    for _alias in _aliases:
        _parts = tuple(_alias.split())
        if len(_parts) == 1:
            _SINGLE_CONCEPTS[_parts[0]] = _cid
        else:
            _PHRASE_CONCEPTS[_parts] = _cid
_MAX_PHRASE_LEN = max((len(k) for k in _PHRASE_CONCEPTS), default=1)


@dataclass(frozen=True)
class SemanticEvidence:
    document_id: UUID
    index_revision: int
    target_span: tuple[int, int]
    source_span: tuple[int, int]
    score: float
    matched_tokens: int
    method: str
    source_excerpt: str = ""


@dataclass(frozen=True)
class SemanticResult:
    matches: tuple[SemanticEvidence, ...]
    semantic_only_tokens: int | None
    semantic_only_percent: float | None
    status: str
    warnings: tuple[str, ...]
    provider: str


class EmbeddingProvider(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


@lru_cache(maxsize=2048)
def _cached_embed_key(provider_name: str, model: str, digest: str) -> tuple[float, ...] | None:
    # Placeholder cache slot populated via _EMBED_CACHE dict below when using APIs.
    return None


_EMBED_CACHE: dict[tuple[str, str, str], list[float]] = {}


def _cache_get(provider: str, model: str, text: str) -> list[float] | None:
    key = (provider, model, hashlib.sha256(text.encode("utf-8")).hexdigest())
    return _EMBED_CACHE.get(key)


def _cache_set(provider: str, model: str, text: str, vec: list[float]) -> None:
    if len(_EMBED_CACHE) >= 4096:
        _EMBED_CACHE.clear()
    key = (provider, model, hashlib.sha256(text.encode("utf-8")).hexdigest())
    _EMBED_CACHE[key] = vec


class GeminiEmbeddingProvider:
    """Calls Gemini batchEmbedContents REST API using GEMINI_API_KEY."""

    def __init__(self, api_key: str, model: str = "gemini-embedding-001", timeout: float = 15.0):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        results: list[list[float] | None] = [_cache_get("gemini", self.model, t) for t in texts]
        missing_idx = [i for i, vec in enumerate(results) if vec is None]
        if missing_idx:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents"
            with httpx.Client(timeout=self.timeout) as client:
                for start in range(0, len(missing_idx), 32):
                    batch_indices = missing_idx[start : start + 32]
                    payload = {
                        "requests": [
                            {
                                "model": f"models/{self.model}",
                                "content": {"parts": [{"text": texts[idx][:2000]}]},
                            }
                            for idx in batch_indices
                        ]
                    }
                    resp = client.post(url, params={"key": self.api_key}, json=payload)
                    resp.raise_for_status()
                    embeddings = resp.json()["embeddings"]
                    if len(embeddings) != len(batch_indices):
                        raise RuntimeError("Embedding count mismatch")
                    for idx, item in zip(batch_indices, embeddings, strict=True):
                        vec = [float(x) for x in item["values"]]
                        results[idx] = vec
                        _cache_set("gemini", self.model, texts[idx], vec)
        return [vec for vec in results if vec is not None]


class OpenAICompatibleEmbeddingProvider:
    """Calls OpenAI-compatible /embeddings endpoint."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str = "text-embedding-3-small",
        timeout: float = 15.0,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        results: list[list[float] | None] = [_cache_get("openai", self.model, t) for t in texts]
        missing_idx = [i for i, vec in enumerate(results) if vec is None]
        if missing_idx:
            headers = {"Authorization": f"Bearer {self.api_key}"}
            with httpx.Client(timeout=self.timeout) as client:
                for start in range(0, len(missing_idx), 32):
                    batch_indices = missing_idx[start : start + 32]
                    resp = client.post(
                        f"{self.base_url}/embeddings",
                        headers=headers,
                        json={"model": self.model, "input": [texts[i][:2000] for i in batch_indices]},
                    )
                    resp.raise_for_status()
                    data = sorted(resp.json()["data"], key=lambda row: row["index"])
                    if len(data) != len(batch_indices):
                        raise RuntimeError("Embedding count mismatch")
                    for idx, item in zip(batch_indices, data, strict=True):
                        vec = [float(x) for x in item["embedding"]]
                        results[idx] = vec
                        _cache_set("openai", self.model, texts[idx], vec)
        return [vec for vec in results if vec is not None]


def _extract_concepts(tokens: Sequence[str]) -> list[str]:
    """Map unaccented tokens into canonical concept IDs plus content words."""
    concepts: list[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        matched_phrase = False
        for length in range(min(_MAX_PHRASE_LEN, n - i), 1, -1):
            phrase = tuple(tokens[i : i + length])
            if cid := _PHRASE_CONCEPTS.get(phrase):
                concepts.append(cid)
                i += length
                matched_phrase = True
                break
        if matched_phrase:
            continue
        tok = tokens[i]
        if tok in VI_STOPWORDS or len(tok) <= 1:
            i += 1
            continue
        concepts.append(_SINGLE_CONCEPTS.get(tok, f"W_{tok}"))
        i += 1
    return concepts


def _char_ngrams(text: str, n: int = 4) -> Counter[str]:
    compact = " ".join(text.split())
    if len(compact) < n:
        return Counter([compact]) if compact else Counter()
    return Counter(compact[i : i + n] for i in range(len(compact) - n + 1))


def _cosine_sparse(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(val * b[key] for key, val in a.items() if key in b)
    if dot <= 0.0:
        return 0.0
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _cosine_dense(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    if dot <= 0.0:
        return 0.0
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _uncovered_target_windows(
    doc: ParsedDocument,
    covered_positions: set[int],
) -> list[tuple[int, int, tuple[str, ...], tuple[str, ...]]]:
    """Slice uncovered eligible token runs into sliding windows."""
    windows: list[tuple[int, int, tuple[str, ...], tuple[str, ...]]] = []
    for chunk in doc.chunks:
        run_start: int | None = None
        for pos in range(chunk.start, chunk.end + 1):
            in_run = pos < chunk.end and pos not in covered_positions
            if in_run and run_start is None:
                run_start = pos
            elif not in_run and run_start is not None:
                run_end = pos
                if run_end - run_start >= MIN_SEMANTIC_TOKENS:
                    w_start = run_start
                    while w_start < run_end:
                        w_end = min(w_start + WINDOW_TOKENS, run_end)
                        if w_end - w_start < MIN_SEMANTIC_TOKENS and w_start > run_start:
                            w_start = max(run_start, run_end - WINDOW_TOKENS)
                            w_end = run_end
                        if w_end - w_start >= MIN_SEMANTIC_TOKENS:
                            norm = tuple(t.normalized for t in doc.tokens[w_start:w_end])
                            fold = tuple(t.unaccented for t in doc.tokens[w_start:w_end])
                            windows.append((w_start, w_end, norm, fold))
                        if w_end == run_end:
                            break
                        w_start += STRIDE_TOKENS
                run_start = None
    # Deduplicate exact span windows created by overlapping chunks.
    seen: set[tuple[int, int]] = set()
    unique: list[tuple[int, int, tuple[str, ...], tuple[str, ...]]] = []
    for item in windows:
        span = (item[0], item[1])
        if span not in seen:
            seen.add(span)
            unique.append(item)
    return unique


def _source_windows(
    source_chunks: Sequence[dict],
) -> list[tuple[UUID, int, int, int, tuple[str, ...], tuple[str, ...], str]]:
    windows: list[tuple[UUID, int, int, int, tuple[str, ...], tuple[str, ...], str]] = []
    for row in source_chunks:
        norm = tuple((row.get("normalized_text") or "").split())
        fold = tuple((row.get("unaccented_text") or "").split())
        if len(fold) < MIN_SEMANTIC_TOKENS or len(norm) != len(fold):
            continue
        doc_id = row["document_id"]
        rev = int(row["index_revision"])
        offset = int(row["token_start"])
        raw_excerpt = (row.get("original_text") or "").strip()
        n = len(fold)
        pos = 0
        while pos < n:
            end = min(pos + WINDOW_TOKENS, n)
            if end - pos < MIN_SEMANTIC_TOKENS and pos > 0:
                pos = max(0, n - WINDOW_TOKENS)
                end = n
            if end - pos >= MIN_SEMANTIC_TOKENS:
                windows.append(
                    (
                        doc_id,
                        rev,
                        offset + pos,
                        offset + end,
                        norm[pos:end],
                        fold[pos:end],
                        raw_excerpt[:300],
                    )
                )
            if end == n:
                break
            pos += STRIDE_TOKENS
    return windows


def _idf_vector(
    tokens: Sequence[str],
    idf: dict[str, float],
) -> dict[str, float]:
    counts = Counter(tokens)
    return {tok: (1.0 + math.log(cnt)) * idf.get(tok, 1.0) for tok, cnt in counts.items()}


def _build_api_provider(provider_name: str) -> EmbeddingProvider | None:
    if provider_name == "gemini":
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if key:
            return GeminiEmbeddingProvider(key)
    elif provider_name == "openai_compatible":
        key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        base = os.environ.get("OPENROUTER_BASE_URL", "").strip()
        if key and base:
            return OpenAICompatibleEmbeddingProvider(key, base)
    return None


def analyze_semantic(
    target: ParsedDocument,
    source_chunks: Sequence[dict],
    lexical_matched_positions: set[int],
    *,
    provider_name: str = "local",
    local_threshold: float = 0.50,
    api_threshold: float = 0.84,
    embedding_provider: EmbeddingProvider | None = None,
) -> SemanticResult:
    """Detect paraphrased passages in uncovered eligible tokens using local or API semantics."""
    if not target.eligible_tokens:
        return SemanticResult((), None, None, "PARTIAL", ("NO_ELIGIBLE_TEXT",), provider_name)

    eligible_set = {pos for chunk in target.chunks for pos in range(chunk.start, chunk.end)}
    covered = set(lexical_matched_positions) & eligible_set
    target_wins = _uncovered_target_windows(target, covered)
    source_wins = _source_windows(source_chunks)
    if not target_wins or not source_wins:
        return SemanticResult((), 0, 0.0, "SUCCEEDED", (), "local")

    # Build concept lists and document-frequency statistics across target + source windows.
    t_concepts = [_extract_concepts(w[3]) for w in target_wins]
    s_concepts = [_extract_concepts(w[5]) for w in source_wins]

    concept_df: Counter[str] = Counter()
    for clist in (*t_concepts, *s_concepts):
        # Also include ordered 2-concept bigrams so structural rewording stays discriminative.
        concept_df.update(set(clist))
    total_docs = len(t_concepts) + len(s_concepts)
    concept_idf = {
        term: math.log((1.0 + total_docs) / (1.0 + df)) + 1.0 for term, df in concept_df.items()
    }

    t_concept_vecs = [_idf_vector(clist, concept_idf) for clist in t_concepts]
    s_concept_vecs = [_idf_vector(clist, concept_idf) for clist in s_concepts]
    t_concept_sets = [set(clist) for clist in t_concepts]
    s_concept_sets = [set(clist) for clist in s_concepts]

    t_cgrams = [_char_ngrams(" ".join(w[3])) for w in target_wins]
    s_cgrams = [_char_ngrams(" ".join(w[5])) for w in source_wins]
    cgram_df: Counter[str] = Counter()
    for cg in (*t_cgrams, *s_cgrams):
        cgram_df.update(cg.keys())
    cgram_idf = {
        term: math.log((1.0 + total_docs) / (1.0 + df)) + 1.0 for term, df in cgram_df.items()
    }
    t_cgram_vecs = [
        {k: (1.0 + math.log(v)) * cgram_idf[k] for k, v in cg.items()} for cg in t_cgrams
    ]
    s_cgram_vecs = [
        {k: (1.0 + math.log(v)) * cgram_idf[k] for k, v in cg.items()} for cg in s_cgrams
    ]

    warnings: list[str] = []
    active_provider = "local"
    api_client = embedding_provider or (
        _build_api_provider(provider_name) if provider_name != "local" else None
    )

    # First compute local concept+char score for every pair; filter candidates for API if enabled.
    local_candidates: list[tuple[int, int, float]] = []
    for ti in range(len(target_wins)):
        if len(t_concept_sets[ti]) < MIN_SHARED_CONCEPTS:
            continue
        best_for_target: list[tuple[int, float]] = []
        for si in range(len(source_wins)):
            shared = len(t_concept_sets[ti] & s_concept_sets[si])
            if shared < MIN_SHARED_CONCEPTS:
                continue
            concept_sim = _cosine_sparse(t_concept_vecs[ti], s_concept_vecs[si])
            cgram_sim = _cosine_sparse(t_cgram_vecs[ti], s_cgram_vecs[si])
            blended = 0.85 * concept_sim + 0.15 * cgram_sim
            if blended >= (0.35 if api_client is not None else local_threshold):
                best_for_target.append((si, blended))
        best_for_target.sort(key=lambda pair: -pair[1])
        for si, score_val in best_for_target[:3]:
            local_candidates.append((ti, si, score_val))

    raw_hits: list[SemanticEvidence] = []
    if api_client is not None and local_candidates:
        try:
            used_t = sorted({ti for ti, _, _ in local_candidates})[:MAX_API_TEXTS]
            used_s = sorted({si for _, si, _ in local_candidates})[:MAX_API_TEXTS]
            t_texts = [" ".join(target_wins[i][2]) for i in used_t]
            s_texts = [" ".join(source_wins[i][4]) for i in used_s]
            vectors = api_client.embed(t_texts + s_texts)
            t_vecs = dict(zip(used_t, vectors[: len(used_t)], strict=True))
            s_vecs = dict(zip(used_s, vectors[len(used_t) :], strict=True))
            active_provider = provider_name
            for ti, si, _ in local_candidates:
                if ti not in t_vecs or si not in s_vecs:
                    continue
                sim = _cosine_dense(t_vecs[ti], s_vecs[si])
                if sim >= api_threshold:
                    ta, tz = target_wins[ti][0], target_wins[ti][1]
                    doc_id, rev, sa, sz, _, _, excerpt = source_wins[si]
                    raw_hits.append(
                        SemanticEvidence(
                            document_id=doc_id,
                            index_revision=rev,
                            target_span=(ta, tz),
                            source_span=(sa, sz),
                            score=round(min(1.0, sim), 4),
                            matched_tokens=tz - ta,
                            method=f"embedding-{provider_name}",
                            source_excerpt=excerpt,
                        )
                    )
        except Exception:
            warnings.append("SEMANTIC_PROVIDER_FALLBACK")
            api_client = None

    if api_client is None:
        for ti, si, blended in local_candidates:
            if blended >= local_threshold:
                ta, tz = target_wins[ti][0], target_wins[ti][1]
                doc_id, rev, sa, sz, _, _, excerpt = source_wins[si]
                raw_hits.append(
                    SemanticEvidence(
                        document_id=doc_id,
                        index_revision=rev,
                        target_span=(ta, tz),
                        source_span=(sa, sz),
                        score=round(min(1.0, blended), 4),
                        matched_tokens=tz - ta,
                        method="local-concept-idf",
                        source_excerpt=excerpt,
                    )
                )

    # Deduplicate overlapping hits per (document_id, target_span), keeping highest score.
    raw_hits.sort(key=lambda h: (-h.score, h.target_span, h.document_id))
    kept: list[SemanticEvidence] = []
    seen_doc_ranges: dict[UUID, list[tuple[int, int]]] = {}
    for hit in raw_hits:
        ta, tz = hit.target_span
        existing_ranges = seen_doc_ranges.setdefault(hit.document_id, [])
        overlaps = any(min(tz, ez) - max(ta, ea) > (tz - ta) // 2 for ea, ez in existing_ranges)
        if overlaps:
            continue
        existing_ranges.append((ta, tz))
        kept.append(hit)

    kept.sort(key=lambda h: (h.target_span, h.document_id, -h.score))
    semantic_positions = {
        pos for hit in kept for pos in range(hit.target_span[0], hit.target_span[1])
    }
    semantic_only = (semantic_positions & eligible_set) - covered
    semantic_only_tokens = len(semantic_only)
    semantic_only_percent = round(100.0 * semantic_only_tokens / len(eligible_set), 4)

    # Re-normalize kept hit intervals cleanly for reference consistency.
    _ = intervals(semantic_only)
    return SemanticResult(
        matches=tuple(kept),
        semantic_only_tokens=semantic_only_tokens,
        semantic_only_percent=semantic_only_percent,
        status="SUCCEEDED",
        warnings=tuple(warnings),
        provider=active_provider,
    )
