"""Academic and Internet external plagiarism retrieval, SSRF-hardened fetching, and Interval Union scoring."""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from uuid import UUID, uuid5

import defusedxml.ElementTree as DET
import httpx

from app.modules.ai.document import Block, ParsedDocument
from app.modules.ai.lexical import CorpusIndex, Evidence, Indexed, Source, intervals
from app.modules.ai.normalization import prepare

EXTERNAL_NAMESPACE = UUID("8b7805d0-28f1-4a76-9f63-3e548ec2b711")
DEFAULT_USER_AGENT = "DATN-Plagiarism-Checker/1.0 (+https://example.edu)"
TRACKING_QUERY_PARAMS = frozenset(
    {
        "fbclid",
        "gclid",
        "dclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "_hsenc",
        "_hsmi",
        "ref",
        "source",
    }
)
BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".arpa", ".lan", ".home")
STRIP_TAGS = frozenset({"script", "style", "noscript", "nav", "footer", "aside", "svg"})
VERIFIABLE_STATUSES = frozenset({"FULL_TEXT_VERIFIED", "ABSTRACT_VERIFIED"})
MIN_EXTERNAL_TEXT_CHARS = 120
MIN_ABSTRACT_CHARS = 40
MAX_REDIRECTS = 3
MAX_HTML_BYTES = 2 * 1024 * 1024
XML_NS = {"atom": "http://www.w3.org/2005/Atom"}


@dataclass(frozen=True)
class ExternalCandidate:
    source_category: str  # ACADEMIC | INTERNET
    provider: str
    title: str
    authors: tuple[str, ...]
    published_year: int | None
    doi: str | None
    url: str
    canonical_url: str
    domain: str
    verification_status: str  # FULL_TEXT_VERIFIED | ABSTRACT_VERIFIED | SNIPPET_ONLY | UNREACHABLE
    query_text: str | None = None
    excerpt: str | None = None
    full_text: str | None = None

    @property
    def deterministic_id(self) -> UUID:
        return uuid5(EXTERNAL_NAMESPACE, self.canonical_url)


@dataclass(frozen=True)
class ExternalMatchRecord:
    candidate: ExternalCandidate
    match_type: str  # EXACT | NEAR_EXACT | SEMANTIC
    alignment_score: float
    target_span: tuple[int, int]
    source_span: tuple[int, int]
    positions: tuple[tuple[int, int], ...]
    target_intervals: tuple[tuple[int, int], ...]
    source_intervals: tuple[tuple[int, int], ...]
    matched_tokens: int
    source_excerpt: str | None


@dataclass(frozen=True)
class ExternalRetrievalOutcome:
    candidates: tuple[ExternalCandidate, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)


class _TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        lower = tag.lower()
        if lower in STRIP_TAGS:
            self._skip_depth += 1
        elif lower in {"p", "br", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in STRIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lower in {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data:
            self._chunks.append(data)

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        lines = [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines()]
        return "\n".join(line for line in lines if line)


def extract_clean_html(raw_html: str) -> str:
    """Strip scripts/styles/nav/footer and collapse whitespace cleanly."""
    if not raw_html:
        return ""
    parser = _TextHTMLParser()
    parser.feed(raw_html)
    parser.close()
    return parser.get_text()


def _strip_jats(text: str | None) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", unescape(text))
    return re.sub(r"\s+", " ", cleaned).strip()


def canonicalize_url(raw_url: str) -> str:
    """Normalize URL and remove common tracking query parameters and fragments."""
    parsed = urlparse((raw_url or "").strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = (parsed.hostname or "").lower()
    if not netloc:
        return (raw_url or "").strip()
    if ":" in netloc:  # IPv6 literal
        netloc = f"[{netloc}]"
    port = parsed.port
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{netloc}:{port}"
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_PARAMS
    ]
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return urlunparse((scheme, netloc, path, "", urlencode(sorted(filtered_params)), ""))


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_public_url(
    raw_url: str,
    *,
    resolver: Callable[..., Sequence] | None = None,
) -> str:
    """Ensure URL targets a public HTTP(S) host; raises ValueError on SSRF vectors."""
    if not raw_url or not isinstance(raw_url, str):
        raise ValueError("Empty URL")
    parsed = urlparse(raw_url.strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Blocked URL scheme: {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise ValueError("Blocked embedded URL credentials")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Missing hostname")
    if host in BLOCKED_HOSTNAMES or any(host.endswith(suffix) for suffix in BLOCKED_SUFFIXES):
        raise ValueError(f"Blocked internal hostname: {host}")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _is_forbidden_ip(host):
            raise ValueError(f"Blocked non-public IP literal: {host}")
        return raw_url.strip()

    resolve_fn = resolver or socket.getaddrinfo
    try:
        infos = resolve_fn(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"DNS resolution failed for {host}: {exc}") from exc
    if not infos:
        raise ValueError(f"No DNS records returned for {host}")
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            raise ValueError(f"Malformed DNS entry for {host}")
        if _is_forbidden_ip(str(sockaddr[0])):
            raise ValueError(f"Blocked resolved private/loopback IP for {host}: {sockaddr[0]}")
    return raw_url.strip()


def safe_fetch_url(
    url: str,
    client: httpx.Client,
    *,
    max_bytes: int = MAX_HTML_BYTES,
    max_redirects: int = MAX_REDIRECTS,
    resolver: Callable[..., Sequence] | None = None,
) -> tuple[str, str]:
    """Fetch public HTML/text URL safely with hop-by-hop redirect SSRF validation."""
    current_url = validate_public_url(url, resolver=resolver)
    for _ in range(max_redirects + 1):
        with client.stream(
            "GET",
            current_url,
            follow_redirects=False,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        ) as response:
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise ValueError("Redirect missing location header")
                next_url = urljoin(current_url, location)
                current_url = validate_public_url(next_url, resolver=resolver)
                continue
            response.raise_for_status()
            ctype = (response.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
            if ctype and not (ctype.startswith("text/html") or ctype.startswith("text/plain") or ctype == "application/xhtml+xml"):
                raise ValueError(f"Unsupported content-type: {ctype}")
            buf = bytearray()
            for chunk in response.iter_bytes(chunk_size=16384):
                buf.extend(chunk)
                if len(buf) >= max_bytes:
                    del buf[max_bytes:]
                    break
            encoding = response.encoding or "utf-8"
            raw_text = bytes(buf).decode(encoding, errors="replace")
            cleaned = raw_text if ctype == "text/plain" else extract_clean_html(raw_text)
            return current_url, cleaned
    raise ValueError("Too many redirects")


def generate_search_queries(doc: ParsedDocument, *, max_queries: int = 5) -> list[str]:
    """Select representative content queries from eligible document blocks."""
    eligible_blocks = {doc.tokens[c.start].block for c in doc.chunks if c.start < c.end}
    ranked_texts: list[tuple[int, int, str]] = []
    seen = set()
    for idx, block in enumerate(doc.blocks):
        if eligible_blocks and block.id not in eligible_blocks:
            continue
        if block.kind in {"heading", "header", "footer", "toc", "reference", "source_code"}:
            continue
        words = [w for w in re.split(r"\s+", block.text.strip()) if len(w) > 1]
        if len(words) < 8:
            continue
        snippet = " ".join(words[:14])
        norm_key = snippet.casefold()
        if norm_key in seen:
            continue
        seen.add(norm_key)
        ranked_texts.append((min(len(words), 60), -idx, snippet))
    ranked_texts.sort(key=lambda item: (-item[0], -item[1]))
    if not ranked_texts:
        tokens = [t.normalized for t in doc.tokens[:14] if len(t.normalized) > 1]
        return [" ".join(tokens)] if len(tokens) >= 4 else []
    return [row[2] for row in ranked_texts[:max_queries]]


def _rebuild_openalex_abstract(inverted_index: dict | None) -> str:
    if not isinstance(inverted_index, dict) or not inverted_index:
        return ""
    slots: dict[int, str] = {}
    for word, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int) and 0 <= pos < 5000:
                slots[pos] = str(word)
    return " ".join(slots[idx] for idx in sorted(slots)).strip()


def search_openalex(
    query: str,
    client: httpx.Client,
    *,
    mailto: str | None = None,
    limit: int = 5,
) -> list[ExternalCandidate]:
    params: dict[str, str | int] = {
        "search": query,
        "per-page": limit,
        "select": "id,doi,title,publication_year,abstract_inverted_index,authorships,primary_location",
    }
    if mailto:
        params["mailto"] = mailto
    resp = client.get("https://api.openalex.org/works", params=params)
    resp.raise_for_status()
    payload = resp.json()
    results = []
    for item in payload.get("results") or []:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        doi = (item.get("doi") or "").replace("https://doi.org/", "").strip() or None
        landing = (item.get("primary_location") or {}).get("landing_page_url")
        raw_url = landing or (f"https://doi.org/{doi}" if doi else None) or item.get("id") or ""
        if not raw_url:
            continue
        canon = canonicalize_url(raw_url)
        domain = (urlparse(canon).hostname or "openalex.org").lower()
        authors = tuple(
            ((a.get("author") or {}).get("display_name") or "").strip()
            for a in (item.get("authorships") or [])[:5]
            if ((a.get("author") or {}).get("display_name") or "").strip()
        )
        abstract = _rebuild_openalex_abstract(item.get("abstract_inverted_index"))
        status = "ABSTRACT_VERIFIED" if len(abstract) >= MIN_ABSTRACT_CHARS else "SNIPPET_ONLY"
        results.append(
            ExternalCandidate(
                source_category="ACADEMIC",
                provider="openalex",
                title=title,
                authors=authors,
                published_year=item.get("publication_year"),
                doi=doi,
                url=raw_url,
                canonical_url=canon,
                domain=domain,
                verification_status=status,
                query_text=query,
                excerpt=abstract[:500] or None,
                full_text=abstract if status == "ABSTRACT_VERIFIED" else None,
            )
        )
    return results


def search_crossref(
    query: str,
    client: httpx.Client,
    *,
    mailto: str | None = None,
    limit: int = 5,
) -> list[ExternalCandidate]:
    params: dict[str, str | int] = {"query.bibliographic": query, "rows": limit}
    if mailto:
        params["mailto"] = mailto
    resp = client.get("https://api.crossref.org/works", params=params)
    resp.raise_for_status()
    items = ((resp.json().get("message") or {}).get("items")) or []
    results = []
    for item in items:
        titles = item.get("title") or []
        title = (titles[0] if titles else "").strip()
        doi = (item.get("DOI") or "").strip() or None
        raw_url = (item.get("URL") or (f"https://doi.org/{doi}" if doi else "")).strip()
        if not title or not raw_url:
            continue
        canon = canonicalize_url(raw_url)
        domain = (urlparse(canon).hostname or "doi.org").lower()
        authors = tuple(
            " ".join(part for part in (a.get("given"), a.get("family")) if part).strip()
            for a in (item.get("author") or [])[:5]
            if a.get("given") or a.get("family")
        )
        year = None
        date_parts = ((item.get("published") or item.get("issued") or {}).get("date-parts")) or []
        if date_parts and date_parts[0] and isinstance(date_parts[0][0], int):
            year = date_parts[0][0]
        abstract = _strip_jats(item.get("abstract"))
        status = "ABSTRACT_VERIFIED" if len(abstract) >= MIN_ABSTRACT_CHARS else "SNIPPET_ONLY"
        results.append(
            ExternalCandidate(
                source_category="ACADEMIC",
                provider="crossref",
                title=title,
                authors=authors,
                published_year=year,
                doi=doi,
                url=raw_url,
                canonical_url=canon,
                domain=domain,
                verification_status=status,
                query_text=query,
                excerpt=abstract[:500] or None,
                full_text=abstract if status == "ABSTRACT_VERIFIED" else None,
            )
        )
    return results


def search_arxiv(query: str, client: httpx.Client, *, limit: int = 5) -> list[ExternalCandidate]:
    resp = client.get(
        "https://export.arxiv.org/api/query",
        params={"search_query": f"all:{query}", "start": 0, "max_results": limit},
    )
    resp.raise_for_status()
    root = DET.fromstring(resp.text)
    results = []
    for entry in root.findall("atom:entry", XML_NS):
        title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", XML_NS) or "")).strip()
        raw_url = (entry.findtext("atom:id", "", XML_NS) or "").strip()
        summary = re.sub(r"\s+", " ", (entry.findtext("atom:summary", "", XML_NS) or "")).strip()
        if not title or not raw_url:
            continue
        published = (entry.findtext("atom:published", "", XML_NS) or "").strip()
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        authors = tuple(
            name.strip()
            for name in (a.findtext("atom:name", "", XML_NS) or "" for a in entry.findall("atom:author", XML_NS)[:5])
            if name.strip()
        )
        canon = canonicalize_url(raw_url)
        status = "ABSTRACT_VERIFIED" if len(summary) >= MIN_ABSTRACT_CHARS else "SNIPPET_ONLY"
        results.append(
            ExternalCandidate(
                source_category="ACADEMIC",
                provider="arxiv",
                title=title,
                authors=authors,
                published_year=year,
                doi=None,
                url=raw_url,
                canonical_url=canon,
                domain="arxiv.org",
                verification_status=status,
                query_text=query,
                excerpt=summary[:500] or None,
                full_text=summary if status == "ABSTRACT_VERIFIED" else None,
            )
        )
    return results


def search_brave(query: str, client: httpx.Client, api_key: str, *, limit: int = 5) -> list[ExternalCandidate]:
    if not api_key:
        return []
    resp = client.get(
        "https://api.search.brave.com/res/v1/web/search",
        params={"q": query, "count": limit},
        headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
    )
    resp.raise_for_status()
    rows = ((resp.json().get("web") or {}).get("results")) or []
    results = []
    for row in rows:
        raw_url = (row.get("url") or "").strip()
        title = (row.get("title") or raw_url).strip()
        desc = re.sub(r"\s+", " ", (row.get("description") or "")).strip()
        if not raw_url:
            continue
        canon = canonicalize_url(raw_url)
        domain = (urlparse(canon).hostname or "").lower()
        results.append(
            ExternalCandidate(
                source_category="INTERNET",
                provider="brave",
                title=title,
                authors=(),
                published_year=None,
                doi=None,
                url=raw_url,
                canonical_url=canon,
                domain=domain,
                verification_status="SNIPPET_ONLY",
                query_text=query,
                excerpt=desc[:500] or None,
                full_text=None,
            )
        )
    return results


def search_gemini_grounding(
    query: str,
    client: httpx.Client,
    api_key: str,
    *,
    model: str = "gemini-2.5-flash",
    limit: int = 5,
) -> list[ExternalCandidate]:
    if not api_key:
        return []
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [
            {
                "parts": [
                    {
                        "text": f"Find authoritative online sources discussing: {query}. Cite direct web sources."
                    }
                ]
            }
        ],
        "tools": [{"google_search": {}}],
    }
    resp = client.post(url, params={"key": api_key}, json=body)
    resp.raise_for_status()
    payload = resp.json()
    candidates_list = payload.get("candidates") or []
    if not candidates_list:
        return []
    grounding = (candidates_list[0].get("groundingMetadata") or {})
    chunks = grounding.get("groundingChunks") or []
    results = []
    for chunk in chunks[:limit]:
        web = chunk.get("web") or {}
        raw_url = (web.get("uri") or "").strip()
        title = (web.get("title") or raw_url).strip()
        if not raw_url:
            continue
        canon = canonicalize_url(raw_url)
        domain = (urlparse(canon).hostname or "").lower()
        results.append(
            ExternalCandidate(
                source_category="INTERNET",
                provider="gemini_grounding",
                title=title,
                authors=(),
                published_year=None,
                doi=None,
                url=raw_url,
                canonical_url=canon,
                domain=domain,
                verification_status="SNIPPET_ONLY",
                query_text=query,
                excerpt=None,
                full_text=None,
            )
        )
    return results


def _deduplicate_candidates(candidates: Iterable[ExternalCandidate]) -> list[ExternalCandidate]:
    by_canon: dict[str, ExternalCandidate] = {}
    seen_dois: set[str] = set()
    for item in candidates:
        doi_key = item.doi.lower() if item.doi else None
        if doi_key and doi_key in seen_dois:
            continue
        existing = by_canon.get(item.canonical_url)
        if existing is not None:
            # Prefer richer verification status
            rank = {"FULL_TEXT_VERIFIED": 3, "ABSTRACT_VERIFIED": 2, "SNIPPET_ONLY": 1, "UNREACHABLE": 0}
            if rank.get(item.verification_status, 0) > rank.get(existing.verification_status, 0):
                by_canon[item.canonical_url] = item
            continue
        by_canon[item.canonical_url] = item
        if doi_key:
            seen_dois.add(doi_key)
    return list(by_canon.values())


def retrieve_external_sources(
    doc: ParsedDocument,
    *,
    check_scope: str,
    settings,
    client: httpx.Client | None = None,
    resolver: Callable[..., Sequence] | None = None,
) -> ExternalRetrievalOutcome:
    """Query configured academic & internet sources, deduplicate, and verify web pages safely."""
    if check_scope not in {"EXTERNAL", "FULL"}:
        return ExternalRetrievalOutcome(())
    timeout = float(getattr(settings, "ai_external_timeout_seconds", 8.0) or 8.0)
    max_queries = int(getattr(settings, "ai_external_max_queries", 5) or 5)
    academic_enabled = bool(getattr(settings, "ai_external_academic_enabled", True))
    web_enabled = bool(getattr(settings, "ai_external_web_enabled", True))
    mailto = getattr(settings, "ai_external_mailto", None)
    brave_key = getattr(settings, "brave_search_api_key", None) or ""
    gemini_key = getattr(settings, "gemini_api_key", None) or ""

    queries = generate_search_queries(doc, max_queries=max_queries)
    if not queries:
        return ExternalRetrievalOutcome((), ("NO_SEARCH_QUERIES",))

    warnings: list[str] = []
    raw_candidates: list[ExternalCandidate] = []
    owns_client = client is None
    http = client or httpx.Client(timeout=timeout, headers={"User-Agent": DEFAULT_USER_AGENT})
    try:
        for query in queries:
            if academic_enabled:
                for name, fn in (
                    ("openalex", lambda q=query: search_openalex(q, http, mailto=mailto, limit=3)),
                    ("crossref", lambda q=query: search_crossref(q, http, mailto=mailto, limit=3)),
                    ("arxiv", lambda q=query: search_arxiv(q, http, limit=3)),
                ):
                    try:
                        raw_candidates.extend(fn())
                    except Exception:
                        warnings.append(f"EXTERNAL_PROVIDER_DEGRADED:{name}")
            if web_enabled:
                if brave_key:
                    try:
                        raw_candidates.extend(search_brave(query, http, brave_key, limit=3))
                    except Exception:
                        warnings.append("EXTERNAL_PROVIDER_DEGRADED:brave")
                elif gemini_key:
                    try:
                        raw_candidates.extend(search_gemini_grounding(query, http, gemini_key, limit=3))
                    except Exception:
                        warnings.append("EXTERNAL_PROVIDER_DEGRADED:gemini_grounding")

        deduped = _deduplicate_candidates(raw_candidates)
        verified: list[ExternalCandidate] = []
        fetch_budget = 12
        for item in deduped:
            if item.source_category == "INTERNET" and item.verification_status == "SNIPPET_ONLY" and fetch_budget > 0:
                fetch_budget -= 1
                try:
                    final_url, cleaned = safe_fetch_url(item.url, http, resolver=resolver)
                    canon = canonicalize_url(final_url)
                    domain = (urlparse(canon).hostname or item.domain).lower()
                    if len(cleaned) >= MIN_EXTERNAL_TEXT_CHARS:
                        verified.append(
                            ExternalCandidate(
                                source_category=item.source_category,
                                provider=item.provider,
                                title=item.title,
                                authors=item.authors,
                                published_year=item.published_year,
                                doi=item.doi,
                                url=final_url,
                                canonical_url=canon,
                                domain=domain,
                                verification_status="FULL_TEXT_VERIFIED",
                                query_text=item.query_text,
                                excerpt=cleaned[:500],
                                full_text=cleaned[:50_000],
                            )
                        )
                    else:
                        verified.append(item)
                except Exception:
                    verified.append(
                        ExternalCandidate(
                            source_category=item.source_category,
                            provider=item.provider,
                            title=item.title,
                            authors=item.authors,
                            published_year=item.published_year,
                            doi=item.doi,
                            url=item.url,
                            canonical_url=item.canonical_url,
                            domain=item.domain,
                            verification_status="UNREACHABLE",
                            query_text=item.query_text,
                            excerpt=item.excerpt,
                            full_text=None,
                        )
                    )
            else:
                verified.append(item)
        return ExternalRetrievalOutcome(tuple(verified), tuple(sorted(set(warnings))))
    finally:
        if owns_client:
            http.close()


def _build_external_doc(candidate: ExternalCandidate, *, exclude_citations: bool) -> ParsedDocument | None:
    text = (candidate.full_text or "").strip()
    if not text:
        return None
    doc = ParsedDocument(
        parser_revision="external-v1",
        blocks=[Block(id="0", text=text, page=1, kind="paragraph")],
        status="COMPLETE",
    )
    prepared = prepare(doc, exclude_citations=exclude_citations)
    if prepared.eligible_tokens < 8:
        return None
    return prepared


def align_external_sources(
    target_doc: ParsedDocument,
    candidates: Sequence[ExternalCandidate],
    *,
    exclude_citations: bool = False,
) -> list[ExternalMatchRecord]:
    """Verify lexical matches against FULL_TEXT_VERIFIED and ABSTRACT_VERIFIED sources only.

    SNIPPET_ONLY and UNREACHABLE candidates are strictly excluded so raw search snippets
    never inflate similarity percentages.
    """
    if not target_doc.eligible_tokens or not candidates:
        return []
    eligible_positions = {pos for chunk in target_doc.chunks for pos in range(chunk.start, chunk.end)}
    sources: list[Source] = []
    candidate_by_id: dict[UUID, ExternalCandidate] = {}
    parsed_by_id: dict[UUID, ParsedDocument] = {}
    for candidate in candidates:
        if candidate.verification_status not in VERIFIABLE_STATUSES:
            continue
        ext_doc = _build_external_doc(candidate, exclude_citations=exclude_citations)
        if ext_doc is None:
            continue
        doc_id = candidate.deterministic_id
        if doc_id in candidate_by_id:
            continue
        candidate_by_id[doc_id] = candidate
        parsed_by_id[doc_id] = ext_doc
        sources.append(Source(document_id=doc_id, index_revision=1, document=ext_doc))
    if not sources:
        return []

    index = CorpusIndex(EXTERNAL_NAMESPACE, sources)
    target_indexed = Indexed(target_doc)
    matches: set[Evidence] = set()
    seen_anchors: set = set()
    from app.modules.ai.lexical import verify_pair

    candidates_pairs, _, _, _ = index.candidates(target_indexed)
    for target_chunk, source_id, source_chunk in candidates_pairs:
        matches.update(
            verify_pair(
                target_indexed,
                index.indexes[source_id],
                target_chunk,
                source_chunk,
                index.sources[source_id],
                seen_anchors,
            )
        )
    # Deduplicate NEAR_EXACT superseded by EXACT for the same candidate
    exact_by_doc: dict[UUID, set[tuple[int, int]]] = {}
    for m in matches:
        if m.kind == "EXACT":
            exact_by_doc.setdefault(m.document_id, set()).update(m.positions)
    records: list[ExternalMatchRecord] = []
    for m in sorted(
        matches,
        key=lambda row: (row.target_span, row.kind, row.document_id, row.source_span, row.positions),
    ):
        if m.kind != "EXACT" and exact_by_doc.get(m.document_id, set()).issuperset(m.positions):
            continue
        # Ensure all target positions sit in eligible text
        filtered_pos = tuple((a, b) for a, b in m.positions if a in eligible_positions)
        if not filtered_pos:
            continue
        cand = candidate_by_id[m.document_id]
        ext_doc = parsed_by_id[m.document_id]
        span_len = max(m.target_span[1] - m.target_span[0], m.source_span[1] - m.source_span[0], 1)
        alignment_score = round(
            1.0 if m.kind == "EXACT" else max(0.0, min(1.0, len(filtered_pos) / span_len)),
            4,
        )
        matched_tokens = len({a for a, _ in filtered_pos})
        if matched_tokens < 1:
            continue
        src_spans = ext_doc.original_spans(m.source_span[0], m.source_span[1])
        src_blocks = {b.id: b.text for b in ext_doc.blocks}
        b_id, s_lo, s_hi = src_spans[0]
        excerpt = src_blocks[b_id][s_lo : min(s_hi, s_lo + 256)]
        records.append(
            ExternalMatchRecord(
                candidate=cand,
                match_type=m.kind,
                alignment_score=alignment_score,
                target_span=(min(a for a, _ in filtered_pos), max(a for a, _ in filtered_pos) + 1),
                source_span=m.source_span,
                positions=filtered_pos,
                target_intervals=intervals(a for a, _ in filtered_pos),
                source_intervals=intervals(b for _, b in filtered_pos),
                matched_tokens=matched_tokens,
                source_excerpt=excerpt,
            )
        )
    return records


def merge_intervals(raw_intervals: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    """Compute sorted union of half-open intervals [start, end)."""
    valid = sorted((int(a), int(b)) for a, b in raw_intervals if b > a)
    if not valid:
        return []
    merged: list[list[int]] = [[valid[0][0], valid[0][1]]]
    for start, end in valid[1:]:
        if start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1][1] = end
        else:
            merged.append([start, end])
    return [(a, b) for a, b in merged]


def interval_token_count(raw_intervals: Iterable[tuple[int, int]]) -> int:
    return sum(end - start for start, end in merge_intervals(raw_intervals))


def compute_source_breakdown(
    eligible_tokens: int,
    *,
    internal_intervals: Iterable[tuple[int, int]] = (),
    academic_intervals: Iterable[tuple[int, int]] = (),
    internet_intervals: Iterable[tuple[int, int]] = (),
    semantic_only_tokens: int = 0,
) -> dict:
    """Compute exact non-overlapping token coverage per source group using Interval Union."""
    int_merged = merge_intervals(internal_intervals)
    acad_merged = merge_intervals(academic_intervals)
    net_merged = merge_intervals(internet_intervals)
    ext_merged = merge_intervals([*acad_merged, *net_merged])
    all_lexical_merged = merge_intervals([*int_merged, *ext_merged])

    int_tokens = interval_token_count(int_merged)
    acad_tokens = interval_token_count(acad_merged)
    net_tokens = interval_token_count(net_merged)
    ext_tokens = interval_token_count(ext_merged)
    lexical_union_tokens = interval_token_count(all_lexical_merged)
    overall_tokens = min(eligible_tokens, lexical_union_tokens + max(0, semantic_only_tokens)) if eligible_tokens > 0 else 0

    def _pct(tokens: int) -> float | None:
        if eligible_tokens <= 0:
            return None
        return round(100.0 * min(tokens, eligible_tokens) / eligible_tokens, 2)

    return {
        "eligible_tokens": eligible_tokens,
        "internal_tokens": int_tokens,
        "internal_percent": _pct(int_tokens),
        "academic_tokens": acad_tokens,
        "academic_percent": _pct(acad_tokens),
        "internet_tokens": net_tokens,
        "internet_percent": _pct(net_tokens),
        "external_tokens": ext_tokens,
        "external_percent": _pct(ext_tokens),
        "overall_tokens": overall_tokens,
        "overall_percent": _pct(overall_tokens),
    }
