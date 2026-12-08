"""Integration tests for Chặng 4 Document Viewer, Recalculate, Version Compare, and Hashed Export."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from pypdf import PdfReader
from sqlalchemy import text

from app.modules.ai.external_sources import ExternalCandidate, ExternalRetrievalOutcome
from tests.test_academic import post
from tests.test_ai_api import (
    AI,
    DOCX,
    KEY,
    VERSION,
    login,
    saved,
    similarity_fixture,  # noqa: F401
    upload,
    worker_for,
)
from tests.test_thesis_proposals import BASE
from tests.test_thesis_submissions_review import (  # noqa: F401
    assigned_setup,
    assigned_setup_fixture,
    file_services,
    file_services_fixture,
    school,
    school_fixture,
    thesis_setup,
    thesis_setup_fixture,
)


def _ensure_pdf_font(monkeypatch):
    if not Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").is_file():
        for win_font in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/tahoma.ttf"):
            if Path(win_font).is_file():
                monkeypatch.setenv("AI_EXPORT_FONT_PATH", win_font)
                return


def test_viewer_document_recalculate_compare_and_hashed_export(
    client, db, similarity_fixture, monkeypatch, create_user  # noqa: F811
):
    import app.modules.ai.worker as worker_mod

    _ensure_pdf_font(monkeypatch)
    setup, assignment, offering, faculty, _, path, _ = similarity_fixture
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")

    acad_para = (
        "Nghiên cứu hệ thống phát hiện đạo văn tiếng Việt sử dụng thuật toán Winnowing và chỉ mục "
        "nghịch đảo để đối chiếu chính xác các đoạn trùng lặp trong đồ án tốt nghiệp."
    )
    net_para = (
        "Giải pháp kiểm tra nguồn Internet áp dụng bộ phân tích HTML chống SSRF nhằm bảo vệ hạ tầng "
        "mạng nội bộ khi tải trang tham khảo công khai."
    )
    clean_extra = (
        "Phần kết luận này hoàn toàn được sinh viên tự viết mới để thay thế cho đoạn văn bản "
        "không phù hợp từ các phiên bản nháp trước đó của luận văn."
    )

    monkeypatch.setattr(
        worker_mod,
        "retrieve_external_sources",
        lambda doc, **_kwargs: ExternalRetrievalOutcome(
            candidates=(
                ExternalCandidate(
                    source_category="ACADEMIC",
                    provider="openalex",
                    title="OpenAlex Vietnamese Plagiarism Paper",
                    authors=("Tran A",),
                    published_year=2025,
                    doi="10.1000/ch4.acad",
                    url="https://openalex.org/W4001",
                    canonical_url="https://openalex.org/W4001",
                    domain="openalex.org",
                    verification_status="ABSTRACT_VERIFIED",
                    query_text="winnowing",
                    excerpt=acad_para,
                    full_text=acad_para,
                ),
                ExternalCandidate(
                    source_category="INTERNET",
                    provider="brave",
                    title="SSRF Safe Crawler Architecture",
                    authors=(),
                    published_year=None,
                    doi=None,
                    url="https://sec.example.org/ssrf-crawler",
                    canonical_url="https://sec.example.org/ssrf-crawler",
                    domain="sec.example.org",
                    verification_status="FULL_TEXT_VERIFIED",
                    query_text="ssrf",
                    excerpt=net_para,
                    full_text=net_para,
                ),
            )
        ),
    )

    # Seed internal source matching acad_para
    int_doc = Document()
    int_doc.add_paragraph(acad_para)
    login(client, setup["faculty"])
    src_up = upload(client, content=saved(int_doc), name="ch4_src.docx", mime=DOCX, category="REPORT")
    assert src_up.status_code == 201
    seed = client.post(
        AI + "/corpus/seed",
        headers={"Idempotency-Key": "ch4-seed-1"},
        json={
            "file_id": src_up.json()["data"]["id"],
            "offering_id": offering,
            "faculty_id": faculty,
            "evidence_ref": "CH4_QA",
        },
    )
    assert seed.status_code == 202
    worker = worker_for(db)
    assert worker.run_once()

    # Submit v1 under FULL scope -> hits INTERNAL + ACADEMIC + INTERNET
    monkeypatch.setenv("AI_DEFAULT_OFFICIAL_SCOPE", "FULL")
    v1_doc = Document()
    v1_doc.add_paragraph(acad_para)
    v1_doc.add_paragraph(net_para)
    login(client, setup["student"])
    up1 = upload(client, content=saved(v1_doc), name="ch4_v1.docx", mime=DOCX, category="REPORT")
    assert up1.status_code == 201
    sub1 = client.post(path, json={"report_file_id": up1.json()["data"]["id"]})
    assert sub1.status_code == 201
    v1 = sub1.json()["data"]["current_version_id"]
    assert worker.run_once()

    rep1_wrap = client.get(f"{VERSION}/{v1}/similarity-report").json()["data"]["latest_usable_report"]
    r1_id = rep1_wrap["report_id"]
    r1_detail = client.get(f"{AI}/similarity-reports/{r1_id}").json()["data"]
    assert len(r1_detail["report_hash"]) == 64

    # 1. Stored Document Viewer endpoint
    doc_resp = client.get(f"{AI}/similarity-reports/{r1_id}/document")
    assert doc_resp.status_code == 200
    doc_data = doc_resp.json()["data"]
    assert not doc_data["redacted"]
    assert len(doc_data["blocks"]) >= 2
    assert any("Winnowing" in b["text"] for b in doc_data["blocks"])

    # 2. Read-only dynamic exclusion recalculate
    orig_pct = r1_detail["lexical_percent"]
    recalc_no_internet = client.post(
        f"{AI}/similarity-reports/{r1_id}/recalculate",
        json={"exclude_categories": ["INTERNET"]},
    )
    assert recalc_no_internet.status_code == 200
    recalc_data = recalc_no_internet.json()["data"]
    assert recalc_data["recalculated"] is True
    assert recalc_data["lexical_percent"] < orig_pct
    assert recalc_data["excluded_match_count"] >= 1
    assert recalc_data["source_breakdown"]["internet_percent"] == 0.0
    # Original immutable DB report remains unchanged
    assert client.get(f"{AI}/similarity-reports/{r1_id}").json()["data"]["lexical_percent"] == orig_pct

    recalc_high_min = client.post(
        f"{AI}/similarity-reports/{r1_id}/recalculate",
        json={"min_match_tokens": 999},
    )
    assert recalc_high_min.status_code == 200
    assert recalc_high_min.json()["data"]["lexical_percent"] == 0.0
    assert recalc_high_min.json()["data"]["kept_match_count"] == 0

    # 3. Export CSV & PDF with matching X-Report-SHA256
    login(client, setup["faculty"])
    csv_resp = client.get(f"{AI}/similarity-reports/{r1_id}/export?format=csv")
    pdf_resp = client.get(f"{AI}/similarity-reports/{r1_id}/export?format=pdf")
    assert csv_resp.status_code == 200
    assert pdf_resp.status_code == 200
    assert csv_resp.headers["X-Report-SHA256"] == r1_detail["report_hash"]
    assert pdf_resp.headers["X-Report-SHA256"] == r1_detail["report_hash"]
    csv_text = csv_resp.content.decode("utf-8-sig")
    assert r1_detail["report_hash"] in csv_text
    assert "https://openalex.org/W4001" in csv_text
    pdf_text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf_resp.content)).pages)
    assert "Mã toàn vẹn SHA-256" in pdf_text
    assert r1_detail["report_hash"][:24] in pdf_text.replace("\n", "")

    # 4. Version comparison v1 <-> v2 (remove net_para in v2 -> resolved_matches + negative delta)
    monkeypatch.setenv("AI_DEFAULT_OFFICIAL_SCOPE", "INTERNAL")
    v2_doc = Document()
    v2_doc.add_paragraph(acad_para)
    v2_doc.add_paragraph(clean_extra)
    login(client, setup["student"])
    up2 = upload(client, content=saved(v2_doc), name="ch4_v2.docx", mime=DOCX, category="REPORT")
    assert up2.status_code == 201
    sub2 = client.post(path, json={"report_file_id": up2.json()["data"]["id"]})
    assert sub2.status_code == 201
    v2 = sub2.json()["data"]["current_version_id"]
    assert worker.run_once()

    cmp_resp = client.get(f"{VERSION}/{v2}/compare", params={"other_version_id": v1})
    assert cmp_resp.status_code == 200, cmp_resp.text
    cmp_data = cmp_resp.json()["data"]
    assert cmp_data["delta_lexical_percent"] < 0
    assert "CHECK_SCOPE_MISMATCH" in cmp_data["warnings"]
    assert len(cmp_data["resolved_matches"]) >= 1
    assert len(cmp_data["persisted_matches"]) >= 1

    # Cross-assignment comparison must be blocked; PANEL cannot access /compare
    other_ver = db.scalar(
        text("SELECT id FROM public.thesis_submission_versions WHERE id NOT IN (:v1, :v2) LIMIT 1"),
        {"v1": v1, "v2": v2},
    )
    if other_ver:
        assert client.get(f"{VERSION}/{v2}/compare", params={"other_version_id": other_ver}).status_code in {403, 404, 409}

    # Verify v2 and mark assignment READY before binding a defense panel
    rep2_wrap = client.get(f"{VERSION}/{v2}/similarity-report").json()["data"][
        "latest_usable_report"
    ]
    login(client, setup["faculty"])
    assert (
        client.post(
            f"{AI}/similarity-reports/{rep2_wrap['report_id']}/reviews",
            headers=KEY,
            json={"action": "FACULTY_CONCLUSION", "text": "Xác nhận kiểm thử Chặng 4"},
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"{BASE}/submissions/{sub2.json()['data']['id']}/verify",
            json={
                "decision": "VERIFIED",
                "reason": "Đạt yêu cầu kiểm thử Chặng 4",
                "expected_version_id": v2,
                "expected_report_id": rep2_wrap["report_id"],
                "expected_generation": rep2_wrap["generation"],
                "expected_revisions": rep2_wrap["revisions"],
            },
        ).status_code
        == 200
    )
    login(client, setup["advisor1"])
    assert (
        client.patch(
            f"{BASE}/assignments/{assignment}/defense-eligibility",
            json={"defense_eligibility": "READY", "reason": "Đủ điều kiện bảo vệ Chặng 4"},
        ).status_code
        == 200
    )

    panel_user = create_user("PANEL", faculty=faculty)
    login(client, setup["school"]["trainer"])
    post(
        client,
        "staff",
        {
            "user_id": str(panel_user["id"]),
            "staff_code": "CH4PAN",
            "full_name": "Cán bộ hội đồng Ch4",
            "faculty_id": faculty,
            "reason": "Kiểm thử phân quyền Chặng 4",
        },
    )
    panel = db.scalar(
        text("""
        INSERT INTO public.defense_panels(offering_id,name,session_at,status)
        VALUES (:offering,'CompareGuard',now()+interval '1 day','CONFIRMED') RETURNING id
    """),
        {"offering": offering},
    )
    db.execute(
        text("INSERT INTO public.panel_members(panel_id,staff_id,role) VALUES (:panel,:staff,'CHAIR')"),
        {"panel": panel, "staff": panel_user["id"]},
    )
    schedule = db.scalar(
        text("""
        INSERT INTO public.defense_schedules(panel_id,assignment_id,start_at,end_at,room)
        VALUES (:panel,:assignment,now()+interval '1 day',now()+interval '25 hours','P101')
        RETURNING id
    """),
        {"panel": panel, "assignment": assignment},
    )
    db.commit()
    login(client, setup["faculty"])
    assert client.put(f"{AI}/panel-bindings/{schedule}", json={"version_id": v2}).status_code == 200
    login(client, panel_user)
    assert client.get(f"{VERSION}/{v2}/compare", params={"other_version_id": v1}).status_code == 403
    assert client.get(f"{AI}/similarity-reports/{r1_id}/document").status_code == 403
    assert client.post(f"{AI}/similarity-reports/{r1_id}/recalculate", json={}).status_code == 403
