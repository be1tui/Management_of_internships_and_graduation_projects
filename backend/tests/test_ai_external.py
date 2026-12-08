"""Unit tests for Chặng 3 external plagiarism sources, SSRF defense, and Interval Union."""

from __future__ import annotations

import socket

import httpx
import pytest

from app.modules.ai.document import Block, ParsedDocument
from app.modules.ai.external_sources import (
    ExternalCandidate,
    align_external_sources,
    canonicalize_url,
    compute_source_breakdown,
    extract_clean_html,
    generate_search_queries,
    safe_fetch_url,
    search_arxiv,
    search_brave,
    search_crossref,
    search_gemini_grounding,
    search_openalex,
    validate_public_url,
)
from app.modules.ai.normalization import prepare


def _public_resolver(host, port, type=socket.SOCK_STREAM):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]


def _private_resolver(host, port, type=socket.SOCK_STREAM):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.15", port))]


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.com/file.txt",
        "http://localhost/admin",
        "http://127.0.0.1:8080/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://service.internal/api",
        "http://user:secret@example.com/page",
    ],
)
def test_validate_public_url_blocks_ssrf_vectors(bad_url):
    with pytest.raises(ValueError):
        validate_public_url(bad_url, resolver=_public_resolver)


def test_validate_public_url_blocks_dns_resolving_to_private_ip():
    with pytest.raises(ValueError, match="private/loopback"):
        validate_public_url("https://rebind.example.org/paper", resolver=_private_resolver)


def test_safe_fetch_url_blocks_redirect_to_loopback_and_cleans_html():
    def redirect_to_localhost(request: httpx.Request) -> httpx.Response:
        if request.url.host == "public.example.org":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})
        return httpx.Response(200, text="should never reach")

    client = httpx.Client(transport=httpx.MockTransport(redirect_to_localhost))
    with pytest.raises(ValueError, match="Blocked non-public IP"):
        safe_fetch_url(
            "https://public.example.org/start",
            client,
            resolver=_public_resolver,
        )

    def serve_public_html(request: httpx.Request) -> httpx.Response:
        html = """
        <html>
          <head><style>.x{color:red}</style><script>alert(1)</script></head>
          <body>
            <nav>Menu home login</nav>
            <article>
              <p>Hệ thống phát hiện đạo văn tiếng Việt sử dụng chỉ mục nghịch đảo và ngữ nghĩa.</p>
            </article>
            <footer>Copyright 2026</footer>
          </body>
        </html>
        """
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=html)

    html_client = httpx.Client(transport=httpx.MockTransport(serve_public_html))
    final_url, cleaned = safe_fetch_url(
        "https://public.example.org/article?utm_source=test",
        html_client,
        resolver=_public_resolver,
    )
    assert final_url == "https://public.example.org/article?utm_source=test"
    assert "Hệ thống phát hiện đạo văn" in cleaned
    assert "alert(1)" not in cleaned
    assert "Menu home login" not in cleaned
    assert "Copyright 2026" not in cleaned
    assert canonicalize_url("HTTPS://Example.COM/Path/?utm_source=x&id=1#sec") == "https://example.com/Path?id=1"


def test_extract_clean_html_and_generate_queries_with_str_block_id():
    cleaned = extract_clean_html("<div><script>x=1</script><p>Đoạn một.</p><p>Đoạn hai.</p></div>")
    assert "x=1" not in cleaned
    assert "Đoạn một." in cleaned

    doc = prepare(
        ParsedDocument(
            parser_revision="test-v1",
            blocks=[
                Block(id="b0", text="Chương mở đầu", page=1, kind="heading"),
                Block(
                    id="b1",
                    text=(
                        "Nghiên cứu xây dựng kiến trúc lai kết hợp Winnowing tiếng Việt và mạng nơ-ron "
                        "tìm kiếm ngữ nghĩa phục vụ kiểm tra đồ án tốt nghiệp đại học."
                    ),
                    page=1,
                    kind="paragraph",
                ),
            ],
        )
    )
    queries = generate_search_queries(doc, max_queries=3)
    assert len(queries) == 1
    assert "Nghiên cứu xây dựng kiến trúc lai" in queries[0]


def test_academic_and_internet_provider_parsers():
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "api.openalex.org":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org/W1",
                            "doi": "https://doi.org/10.1000/oa.1",
                            "title": "Vietnamese Plagiarism Detection Hybrid",
                            "publication_year": 2025,
                            "abstract_inverted_index": {
                                "This": [0],
                                "paper": [1],
                                "presents": [2],
                                "a": [3],
                                "hybrid": [4],
                                "lexical": [5],
                                "and": [6],
                                "semantic": [7],
                                "approach": [8],
                                "for": [9],
                                "detecting": [10],
                                "academic": [11],
                                "plagiarism.": [12],
                            },
                            "authorships": [{"author": {"display_name": "Nguyen Van A"}}],
                            "primary_location": {"landing_page_url": "https://journal.example/oa1"},
                        }
                    ]
                },
            )
        if host == "api.crossref.org":
            return httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {
                                "DOI": "10.1000/cr.2",
                                "URL": "https://doi.org/10.1000/cr.2",
                                "title": ["Crossref Thesis Corpus Check"],
                                "author": [{"given": "Tran", "family": "B"}],
                                "published": {"date-parts": [[2024, 5, 1]]},
                                "abstract": "<jats:p>Detailed abstract text long enough to be verified by alignment engine reliably.</jats:p>",
                            }
                        ]
                    }
                },
            )
        if host == "export.arxiv.org":
            atom = """<?xml version="1.0" encoding="UTF-8"?>
            <feed xmlns="http://www.w3.org/2005/Atom">
              <entry>
                <id>http://arxiv.org/abs/2501.00001v1</id>
                <published>2025-01-10T00:00:00Z</published>
                <title>ArXiv Text Alignment Benchmarks</title>
                <summary>Long enough scientific abstract describing banded Smith Waterman alignment and winnowing.</summary>
                <author><name>Le Van C</name></author>
              </entry>
            </feed>"""
            return httpx.Response(200, text=atom)
        if host == "api.search.brave.com":
            return httpx.Response(
                200,
                json={
                    "web": {
                        "results": [
                            {
                                "url": "https://blog.example.org/post",
                                "title": "Blog Overview",
                                "description": "Short search snippet only.",
                            }
                        ]
                    }
                },
            )
        if host == "generativelanguage.googleapis.com":
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "groundingMetadata": {
                                "groundingChunks": [
                                    {"web": {"uri": "https://wiki.example.org/topic", "title": "Wiki Topic"}}
                                ]
                            }
                        }
                    ]
                },
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    oa = search_openalex("hybrid plagiarism", client)
    cr = search_crossref("hybrid plagiarism", client)
    ax = search_arxiv("hybrid plagiarism", client)
    br = search_brave("hybrid plagiarism", client, "brave-key")
    gm = search_gemini_grounding("hybrid plagiarism", client, "gemini-key")

    assert oa[0].verification_status == "ABSTRACT_VERIFIED"
    assert oa[0].authors == ("Nguyen Van A",)
    assert oa[0].doi == "10.1000/oa.1"
    assert cr[0].verification_status == "ABSTRACT_VERIFIED"
    assert cr[0].published_year == 2024
    assert "<jats:p>" not in (cr[0].full_text or "")
    assert ax[0].verification_status == "ABSTRACT_VERIFIED"
    assert br[0].verification_status == "SNIPPET_ONLY"
    assert gm[0].verification_status == "SNIPPET_ONLY"
    assert gm[0].source_category == "INTERNET"


def test_align_external_excludes_snippets_and_computes_interval_union():
    shared = (
        "Hệ thống phát hiện đạo văn tiếng Việt sử dụng thuật toán Winnowing kết hợp kiểm tra ngữ nghĩa hiện đại."
    )
    target = prepare(
        ParsedDocument(
            parser_revision="test-v1",
            blocks=[Block(id="0", text=shared, page=1, kind="paragraph")],
        )
    )
    snippet_only = ExternalCandidate(
        source_category="INTERNET",
        provider="brave",
        title="Snippet Only",
        authors=(),
        published_year=None,
        doi=None,
        url="https://snippet.example/p",
        canonical_url="https://snippet.example/p",
        domain="snippet.example",
        verification_status="SNIPPET_ONLY",
        excerpt=shared,
        full_text=shared,  # Even if present, SNIPPET_ONLY must never align.
    )
    verified_acad = ExternalCandidate(
        source_category="ACADEMIC",
        provider="openalex",
        title="Verified Paper",
        authors=("Author A",),
        published_year=2025,
        doi="10.1000/test",
        url="https://journal.example/p",
        canonical_url="https://journal.example/p",
        domain="journal.example",
        verification_status="ABSTRACT_VERIFIED",
        excerpt=shared,
        full_text=shared,
    )
    matches = align_external_sources(target, [snippet_only, verified_acad])
    assert len(matches) == 1
    assert matches[0].candidate.provider == "openalex"
    assert matches[0].match_type == "EXACT"

    # Overlapping intervals [0, 10) across all 3 categories must never double-count > 10 tokens.
    breakdown = compute_source_breakdown(
        eligible_tokens=20,
        internal_intervals=[(0, 10)],
        academic_intervals=[(0, 10)],
        internet_intervals=[(5, 12)],
        semantic_only_tokens=3,
    )
    assert breakdown["internal_percent"] == 50.0
    assert breakdown["academic_percent"] == 50.0
    assert breakdown["internet_percent"] == 35.0
    assert breakdown["external_percent"] == 60.0  # [0, 12) = 12/20 = 60%
    assert breakdown["overall_percent"] == 75.0  # 12 + 3 = 15/20 = 75%
