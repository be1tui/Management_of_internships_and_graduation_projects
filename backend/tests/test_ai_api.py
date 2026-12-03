"""Phase 6 API regression against real QA DB and stack, using synthetic fixtures only."""

import io
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from docx import Document
from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.modules.ai.document import ParserError
from app.modules.ai.exporter import safe_cell
from app.modules.ai.jobs import Jobs
from app.modules.ai.parser import IsolatedParser
from app.modules.ai.worker import Worker
from tests.test_academic import post
from tests.test_ai_parser import DOCX, allow, saved
from tests.test_auth import login
from tests.test_files import upload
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

AI = "/api/v1/ai"
VERSION = BASE + "/submission-versions"
KEY = {"Idempotency-Key": "fixture-request"}


@pytest.fixture
def similarity_fixture(client, db, assigned_setup, monkeypatch):  # noqa: F811
    doc = Document()
    doc.add_paragraph("Tài liệu tự tạo kiểm tra báo cáo tương đồng và quyền theo phiên bản.")
    content = saved(doc)
    allow(monkeypatch, content)
    student = assigned_setup["student"]
    login(client, student)
    file = upload(client, content=content, name="baocao.docx", mime=DOCX, category="REPORT")
    assert file.status_code == 201 and file.json()["data"]["status"] == "READY"
    assignment = assigned_setup["assignment_id"]
    sub_path = f"{BASE}/assignments/{assignment}/submissions"
    ids = db.execute(
        text("""
        SELECT o.id,o.faculty_id FROM public.thesis_assignments a
        JOIN public.course_offerings o ON o.id=a.offering_id WHERE a.id=:id
    """),
        {"id": assignment},
    ).one()
    db.execute(
        text("""
        UPDATE public.course_offerings SET thesis_submission_deadline=now()+interval '30 minutes'
        WHERE id=:id
    """),
        {"id": ids[0]},
    )
    db.commit()
    return (
        assigned_setup,
        assignment,
        str(ids[0]),
        str(ids[1]),
        file.json()["data"]["id"],
        sub_path,
        content,
    )


def enqueue_seed(client, data):
    setup, _, offering, faculty, _, _, content = data
    login(client, setup["faculty"])
    file = upload(client, content=content, name="source.docx", mime=DOCX, category="REPORT")
    response = client.post(
        AI + "/corpus/seed",
        headers=KEY,
        json={
            "file_id": file.json()["data"]["id"],
            "offering_id": offering,
            "faculty_id": faculty,
            "evidence_ref": "QA_PHASE6",
            "expires_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
        },
    )
    assert response.status_code == 202, response.text
    return response.json()["data"]


def worker_for(db):
    return Worker(
        sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint"),
        IsolatedParser(),
    )


@pytest.mark.skipif(os.environ.get("DATN_AI_PARSER_QA") != "1", reason="requires real parser image")
def test_auto_draft_reports_verify_review_exports_and_revoke(
    client, db, similarity_fixture, monkeypatch, create_user
):
    setup, assignment, offering, faculty, file_id, path, _ = similarity_fixture
    seed = enqueue_seed(client, similarity_fixture)
    worker = worker_for(db)
    assert worker.run_once()
    login(client, setup["student"])
    precheck = f"{BASE}/assignments/{assignment}/similarity-precheck"
    draft = client.post(precheck, json={"file_id": file_id}, headers=KEY)
    assert draft.status_code == 202 and draft.json()["data"]["remaining"] == 1
    assert client.post(precheck, json={"file_id": file_id}, headers=KEY).json() == draft.json()
    assert client.get(precheck + "s").json()["meta"]["total"] == 1
    assert worker.run_once()
    assert client.get(precheck + "s").json()["data"]["quota"]["charged"] == 1
    draft_report = client.get(precheck + "s").json()["data"]["items"][0]["report_id"]
    assert client.get(f"{AI}/similarity-reports/{draft_report}").status_code == 200

    response = client.post(path, json={"report_file_id": file_id})
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["similarity"]["state"] == "QUEUED"
    job = data["similarity"]["job_id"]
    version = data["current_version_id"]
    assert worker.run_once()
    assert client.get(f"{AI}/jobs/{job}").json()["data"]["status"] == "SUCCEEDED"
    last = client.get(f"{VERSION}/{version}/similarity-report").json()["data"]
    report = last["latest_usable_report"]
    assert report["lexical_percent"] == 100
    assert client.get(f"{VERSION}/{version}/similarity-reports").json()["meta"]["total"] == 1
    report_id = report["report_id"]
    url = f"{AI}/similarity-reports/{report_id}"
    assert client.get(AI + "/faculty/offerings").status_code == 403
    match = client.get(url + "/matches").json()["data"][0]
    assert match["source_label"].startswith("Nguon-")
    assert match["target_excerpt"].startswith("Tài liệu")
    assert (
        not {"document_id", "file_id", "source_excerpt", "source_locations", "checksum"}
        & match.keys()
    )
    assert client.get(url + "/export").status_code == 403
    assert (
        client.post(
            url + "/reviews",
            headers=KEY,
            json={
                "action": "STUDENT_EXPLANATION",
                "text": "Đây là tài liệu kiểm thử tổng hợp",
            },
        ).status_code
        == 201
    )

    login(client, setup["faculty"])
    listing = client.get(AI + "/faculty/offerings")
    assert listing.status_code == 200 and listing.headers["Cache-Control"] == "no-store"
    assert [item["id"] for item in listing.json()["data"]] == [offering]
    query = {"offering_id": offering, "state": "SUCCEEDED"}
    submissions = client.get(AI + "/faculty/submissions", params=query)
    assert submissions.status_code == 200, submissions.text
    assert [item["version_id"] for item in submissions.json()["data"]] == [version]
    history = client.get(AI + "/faculty/submissions", params={**query, "assignment_id": assignment})
    assert history.json()["data"][0]["is_current"]
    assert (
        client.get(AI + "/faculty/submissions", params={**query, "state": "FAILED"}).json()["data"]
        == []
    )
    assert (
        client.get(AI + "/faculty/submissions", params={**query, "state": "invalid"}).status_code
        == 422
    )
    assert (
        client.get(AI + "/faculty/submissions", params={"offering_id": str(uuid4())}).status_code
        == 404
    )
    for scope, expected in (
        ("ACTIVE_WITHIN_OFFERING", [seed["document_id"]]),
        ("CORPUS_HISTORICAL", []),
    ):
        sources = client.get(AI + "/corpus", params={"faculty_id": faculty, "scope": scope})
        assert sources.status_code == 200, sources.text
        assert [item["id"] for item in sources.json()["data"]] == expected
    assert client.get(f"{AI}/similarity-reports/{draft_report}").status_code == 404
    monkeypatch.setenv("AI_REQUIRE_REVIEW_BEFORE_VERIFY", "true")
    verify = f"{BASE}/submissions/{data['id']}/verify"
    expected = {
        "decision": "VERIFIED",
        "reason": "Xác minh tài liệu kiểm thử",
        "expected_version_id": version,
        "expected_report_id": report_id,
        "expected_generation": report["generation"],
        "expected_revisions": report["revisions"],
    }
    assert client.patch(verify, json=expected).status_code == 409
    review = {"action": "FACULTY_CONCLUSION", "text": "Đã xem bằng chứng kiểm thử"}
    first = client.post(url + "/reviews", headers=KEY, json=review)
    assert first.status_code == 201, first.text
    assert client.post(url + "/reviews", headers=KEY, json=review).json() == first.json()
    assert (
        client.post(
            url + "/reviews", headers=KEY, json={**review, "text": "Nội dung khác"}
        ).status_code
        == 409
    )
    assert client.patch(verify, json={**expected, "expected_generation": 2}).status_code == 409
    assert client.patch(verify, json=expected).status_code == 200
    login(client, setup["advisor1"])
    eligibility = client.patch(
        f"{BASE}/assignments/{assignment}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Đủ điều kiện kiểm thử bảo vệ"},
    )
    assert eligibility.status_code == 200, eligibility.text
    panel_user = create_user("PANEL", faculty=faculty)
    login(client, setup["school"]["trainer"])
    post(
        client,
        "staff",
        {
            "user_id": str(panel_user["id"]),
            "staff_code": "P6SUM",
            "full_name": "Cán bộ hội đồng",
            "faculty_id": faculty,
            "reason": "Cán bộ kiểm thử Phase 6",
        },
    )
    panel = db.scalar(
        text("""
        INSERT INTO public.defense_panels(offering_id,name,session_at,status)
        VALUES (:offering,'Fixture',now()+interval '1 day','CONFIRMED') RETURNING id
    """),
        {"offering": offering},
    )
    db.execute(
        text("""
        INSERT INTO public.panel_members(panel_id,staff_id,role) VALUES (:panel,:staff,'CHAIR')
    """),
        {"panel": panel, "staff": panel_user["id"]},
    )
    schedule = db.scalar(
        text("""
        INSERT INTO public.defense_schedules(panel_id,assignment_id,start_at,end_at,room)
        VALUES (:panel,:assignment,now()+interval '1 day',now()+interval '25 hours','QA') RETURNING id
    """),
        {"panel": panel, "assignment": assignment},
    )
    db.commit()
    login(client, setup["faculty"])
    bound = client.put(f"{AI}/panel-bindings/{schedule}", json={"version_id": version})
    assert bound.status_code == 200, bound.text
    login(client, panel_user)
    summary = client.get(f"{VERSION}/{version}/similarity-report")
    assert summary.status_code == 200, summary.text
    assert summary.json()["data"]["lexical_percent"] == 100
    assert "coverage" not in summary.json()["data"]
    summary_url = f"{AI}/panel-bindings/{schedule}/summary"
    for_schedule = client.get(summary_url)
    assert for_schedule.status_code == 200, for_schedule.text
    assert for_schedule.json()["data"] == summary.json()["data"]
    assert client.get(f"{AI}/panel-bindings/{uuid4()}/summary").json()["data"] == {
        "state": "NOT_RUN"
    }
    assert client.get(url + "/matches").status_code == 403
    login(client, setup["faculty"])
    assert client.get(summary_url).status_code == 403
    exported = client.get(url + "/export?format=csv")
    assert exported.status_code == 200 and exported.content.startswith(b"\xef\xbb\xbf")
    assert match["source_label"] in exported.content.decode("utf-8-sig")
    pdf = client.get(url + "/export?format=pdf")
    assert pdf.status_code == 200, pdf.text
    assert (
        "Báo cáo kiểm tra tương đồng" in PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text()
    )
    revoke = client.request(
        "DELETE",
        AI + "/corpus/" + seed["document_id"],
        headers=KEY,
        json={"reason": "Thu hồi tài liệu QA"},
    )
    assert revoke.status_code == 200
    assert client.get(url + "/matches").json()["data"] == []
    redacted = client.get(url)
    assert (
        redacted.json()["data"]["redacted"] and redacted.json()["data"]["lexical_percent"] is None
    )
    stale = client.get(AI + "/faculty/submissions", params={**query, "state": "STALE"})
    assert stale.status_code == 200 and stale.json()["data"][0]["version_id"] == version
    assert match["source_label"] not in client.get(url + "/export").content.decode("utf-8-sig")


def test_auto_enqueue_rollback_and_flag_off(client, db, similarity_fixture, monkeypatch):
    _, _, _, _, file_id, path, _ = similarity_fixture

    def fault(*_args, **_kwargs):
        raise ParserError("QUEUE_LIMIT")

    with monkeypatch.context() as fail:
        fail.setattr(Jobs, "_insert", fault)
        response = client.post(path, json={"report_file_id": file_id})
        assert response.status_code == 429, response.text
    assert client.get(path).json()["data"] is None
    assert db.scalar(text("SELECT count(*) FROM ai.targets")) == 0
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "false")
    posted = client.post(path, json={"report_file_id": file_id})
    assert posted.status_code == 201 and "similarity" not in posted.json()["data"]
    assert db.scalar(text("SELECT count(*) FROM ai.jobs")) == 0
    assert client.get(AI + "/jobs/" + str(uuid4())).status_code == 403


def test_role_boundaries_and_recheck_reconcile(client, db, similarity_fixture, create_user):
    setup, assignment, offering, faculty, file_id, path, _ = similarity_fixture
    v1 = client.post(path, json={"report_file_id": file_id}).json()["data"]["current_version_id"]
    reviewer = create_user("REVIEWER", faculty=faculty)
    panel = create_user("PANEL", faculty=faculty)
    login(client, setup["school"]["trainer"])
    for code, user in [("P6RP", reviewer), ("P6PA", panel)]:
        post(
            client,
            "staff",
            {
                "user_id": str(user["id"]),
                "staff_code": code,
                "full_name": "Giảng viên kiểm thử",
                "faculty_id": faculty,
                "reason": "Cán bộ kiểm thử Phase 6",
            },
        )
    login(client, setup["faculty"])
    assignment_review = client.post(
        "/api/v1/reviewer-assignments",
        json={
            "assignment_id": assignment,
            "reviewer_id": str(reviewer["id"]),
        },
    )
    assert assignment_review.status_code == 201, assignment_review.text
    login(client, setup["student"])
    second = client.post(path, json={"report_file_id": file_id})
    assert second.status_code == 201, second.text
    v2 = second.json()["data"]["current_version_id"]
    login(client, reviewer)
    assert client.get(f"{VERSION}/{v1}/similarity-report").status_code == 200
    assert client.get(f"{VERSION}/{v2}/similarity-report").status_code == 404
    db.execute(
        text("""
        UPDATE public.reviewer_assignments SET status='CANCELLED' WHERE id=:id
    """),
        {"id": assignment_review.json()["data"]["id"]},
    )
    db.commit()
    assert client.get(f"{VERSION}/{v1}/similarity-report").status_code == 404

    login(client, setup["advisor1"])
    assert client.get(f"{VERSION}/{v2}/similarity-reports").status_code == 200
    login(client, setup["advisor2"])
    assert client.get(f"{VERSION}/{v2}/similarity-reports").status_code == 404
    other_student = create_user("STUDENT", faculty=faculty)
    login(client, other_student)
    assert client.get(f"{VERSION}/{v2}/similarity-report").status_code == 404
    assert client.get(f"{BASE}/assignments/{assignment}/similarity-prechecks").status_code == 404
    login(client, setup["other_faculty"])
    assert client.get(f"{VERSION}/{v2}/similarity-report").status_code == 404
    login(client, panel)
    assert client.get(f"{VERSION}/{v1}/similarity-report").status_code == 404
    assert client.get(f"{VERSION}/{v1}/similarity-reports").status_code == 403

    login(client, setup["school"]["trainer"])
    assert client.get(AI + "/statistics", params={"offering_id": offering}).json()["data"][
        "suppressed"
    ]
    assert client.get(f"{VERSION}/{v2}/similarity-report").status_code == 403
    admin = create_user("ADMIN")
    login(client, admin)
    assert client.get(AI + "/operations/status").status_code == 200
    assert client.get(AI + "/jobs/failed").status_code == 200
    assert client.get(f"{VERSION}/{v2}/similarity-report").status_code == 403
    enterprise = create_user("ENTERPRISE")
    login(client, enterprise)
    assert client.get(AI + "/operations/status").status_code == 403
    assert client.get(f"{VERSION}/{v2}/similarity-report").status_code == 403
    client.headers.pop("Authorization")
    assert client.get(AI + "/operations/status").status_code == 401

    login(client, setup["faculty"])
    batch = {"version_ids": [v1, str(uuid4())], "reason": "Chạy lại để kiểm chứng"}
    parent = AI + "/similarity-checks"
    one = client.post(parent + "/recheck", json=batch, headers=KEY)
    assert one.status_code == 202, one.text
    assert "job_id" in one.json()["data"]["items"][0]
    assert one.json()["data"]["items"][1]["code"] == "NOT_FOUND"
    two = client.post(parent + "/recheck", json=batch, headers={"Idempotency-Key": "second-batch"})
    assert two.json()["data"]["items"][0]["code"] == "RECHECK_COOLDOWN"
    failed_id = one.json()["data"]["items"][0]["job_id"]
    db.execute(
        text("""
        UPDATE ai.jobs SET status='FAILED',attempts=max_attempts,error_code='STORAGE_UNAVAILABLE',
           finished_at=clock_timestamp() WHERE id=:id
    """),
        {"id": failed_id},
    )
    db.commit()
    assert client.get(AI + "/jobs/failed").json()["meta"]["total"] == 1
    retry = client.post(
        f"{AI}/jobs/{failed_id}/retry", headers=KEY, json={"reason": "Thử lại lỗi kho file"}
    )
    assert retry.status_code == 202, retry.text
    assert retry.json()["data"]["job_id"] == failed_id
    assert (
        client.post(
            f"{AI}/jobs/{failed_id}/retry", headers=KEY, json={"reason": "Thử lại lỗi kho file"}
        ).json()
        == retry.json()
    )
    assert (
        client.post(
            parent + "/recheck",
            headers=KEY,
            json={
                **batch,
                "version_ids": [str(uuid4()) for _ in range(51)],
            },
        ).status_code
        == 422
    )
    request = {"offering_id": offering, "reason": "Đối soát phiên bản hiện hành"}
    assert client.post(parent + "/reconcile-offering", headers=KEY, json=request).status_code == 409
    db.execute(
        text("""
        UPDATE public.course_offerings SET thesis_submission_deadline=now()-interval '1 minute' WHERE id=:id
    """),
        {"id": offering},
    )
    db.commit()
    result = client.post(parent + "/reconcile-offering", headers=KEY, json=request)
    assert result.status_code == 202, result.text
    assert [row["version_id"] for row in result.json()["data"]["items"]] == [v2]
    other = client.post(
        parent + "/reconcile-offering", headers={"Idempotency-Key": "different"}, json=request
    )
    assert other.json()["data"]["items"] == []


@pytest.mark.parametrize("value", ["=cmd", "  +calc", "-12", " @x", "\tfoo", "\rfoo", "\ufeff=cmd"])
def test_csv_blocks_formula_prefixes(value):
    assert safe_cell(value).startswith("'")


def test_seed_defaults_evidence_ref_and_optional_expiry(client, db, similarity_fixture):
    setup, _, offering, faculty, _, _, content = similarity_fixture
    login(client, setup["faculty"])
    up = upload(client, content=content, name="seed_opt.docx", mime=DOCX, category="REPORT")
    assert up.status_code == 201, up.text
    fid = up.json()["data"]["id"]
    res = client.post(
        AI + "/corpus/seed",
        json={"file_id": fid, "offering_id": offering, "faculty_id": faculty},
        headers={"Idempotency-Key": "seed-optional-expiry"},
    )
    assert res.status_code == 202, res.text
    doc_id = res.json()["data"]["document_id"]
    row = db.execute(
        text("SELECT evidence_ref, expires_at FROM ai.documents WHERE id=:id"),
        {"id": doc_id},
    ).mappings().one()
    assert row["evidence_ref"] == "SEED_KHOA_2026"
    assert row["expires_at"] is not None


def test_retry_recovers_authority_revoked_seed_job(client, db, similarity_fixture):
    setup, _, offering, faculty, _, _, content = similarity_fixture
    login(client, setup["faculty"])
    up = upload(client, content=content, name="retry_auth.docx", mime=DOCX, category="REPORT")
    assert up.status_code == 201, up.text
    res = client.post(
        AI + "/corpus/seed",
        json={"file_id": up.json()["data"]["id"], "offering_id": offering, "faculty_id": faculty},
        headers={"Idempotency-Key": "seed-retry-auth"},
    )
    assert res.status_code == 202, res.text
    doc_id = res.json()["data"]["document_id"]
    job_id = db.scalar(text("SELECT id FROM ai.jobs WHERE document_id=:id"), {"id": doc_id})
    db.execute(
        text(
            "UPDATE ai.jobs SET status='FAILED', attempts=1, finished_at=clock_timestamp(),"
            " error_code='AUTHORITY_REVOKED' WHERE id=:id"
        ),
        {"id": job_id},
    )
    db.execute(text("UPDATE ai.documents SET index_status='FAILED' WHERE id=:id"), {"id": doc_id})
    db.commit()

    retried = client.post(
        f"{AI}/jobs/{job_id}/retry",
        json={"reason": "Phiên đăng nhập trước đã hết hạn, thử lại bằng phiên hiện tại"},
        headers={"Idempotency-Key": "retry-auth-1"},
    )
    assert retried.status_code == 202, retried.text
    assert db.scalar(text("SELECT status FROM ai.jobs WHERE id=:id"), {"id": job_id}) == "QUEUED"
    assert (
        db.scalar(text("SELECT index_status FROM ai.documents WHERE id=:id"), {"id": doc_id})
        == "PENDING"
    )


def test_corpus_listing_returns_original_name_evidence_and_search(client, similarity_fixture):
    setup, _, offering, faculty, _, _, content = similarity_fixture
    login(client, setup["faculty"])
    up = upload(client, content=content, name="search_demo.docx", mime=DOCX, category="REPORT")
    assert up.status_code == 201, up.text
    res = client.post(
        AI + "/corpus/seed",
        json={
            "file_id": up.json()["data"]["id"],
            "offering_id": offering,
            "faculty_id": faculty,
            "evidence_ref": "OPEN_ACCESS_CNTT",
        },
        headers={"Idempotency-Key": "seed-search-demo"},
    )
    assert res.status_code == 202, res.text

    listed = client.get(
        f"{AI}/corpus",
        params={"faculty_id": faculty, "offering_id": offering, "q": "search_demo"},
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()["data"]
    assert len(items) == 1
    assert items[0]["original_name"] == "search_demo.docx"
    assert items[0]["evidence_ref"] == "OPEN_ACCESS_CNTT"

    empty = client.get(
        f"{AI}/corpus",
        params={"faculty_id": faculty, "offering_id": offering, "q": "khong_ton_tai"},
    )
    assert empty.status_code == 200 and empty.json()["data"] == []


def test_only_verified_final_submission_enters_corpus_and_recheck_in_dev_mode(
    client, db, similarity_fixture, monkeypatch
):
    setup, assignment, offering, faculty, file_id, path, _ = similarity_fixture
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.delenv("AI_PARSER_QA_EXPIRES_AT", raising=False)
    monkeypatch.setenv("AI_AUTO_INDEX_ON_VERIFY", "true")

    # 1. Student draft precheck must NEVER insert into ai.documents.
    login(client, setup["student"])
    precheck = client.post(
        f"{BASE}/assignments/{assignment}/similarity-precheck",
        json={"file_id": file_id},
        headers=KEY,
    )
    assert precheck.status_code == 202, precheck.text
    assert db.scalar(text("SELECT count(*) FROM ai.documents")) == 0

    # 2. Student submission (SUBMITTED) must NOT enter ai.documents before Faculty verification.
    sub_v1 = client.post(path, json={"report_file_id": file_id})
    assert sub_v1.status_code == 201, sub_v1.text
    submission_id = sub_v1.json()["data"]["id"]
    v1 = sub_v1.json()["data"]["current_version_id"]
    assert db.scalar(text("SELECT count(*) FROM ai.documents")) == 0

    # 3. Faculty recheck in dev mode (without AI_PARSER_QA_EXPIRES_AT) must succeed (202, not 500).
    login(client, setup["faculty"])
    recheck_res = client.post(
        f"{AI}/similarity-checks/recheck",
        headers=KEY,
        json={"version_ids": [v1], "reason": "Kiểm tra lại ở chế độ dev"},
    )
    assert recheck_res.status_code == 202, recheck_res.text
    assert "job_id" in recheck_res.json()["data"]["items"][0]

    # 4. CHANGES_REQUESTED must NOT add the submission to ai.documents.
    changes = client.patch(
        f"{BASE}/submissions/{submission_id}/verify",
        json={"decision": "CHANGES_REQUESTED", "reason": "Cần chỉnh sửa trước khi duyệt"},
    )
    assert changes.status_code == 200, changes.text
    assert db.scalar(text("SELECT count(*) FROM ai.documents")) == 0

    # 5. Student resubmits v2 -> Faculty VERIFIED -> only v2 enters CORPUS_HISTORICAL + INDEX_DOCUMENT queued.
    login(client, setup["student"])
    sub_v2 = client.post(path, json={"report_file_id": file_id})
    assert sub_v2.status_code == 201, sub_v2.text
    v2 = sub_v2.json()["data"]["current_version_id"]

    login(client, setup["faculty"])
    verified = client.patch(
        f"{BASE}/submissions/{submission_id}/verify",
        json={"decision": "VERIFIED", "reason": "Duyệt quyển cuối đưa vào kho đối chiếu"},
    )
    assert verified.status_code == 200, verified.text
    corpus_index = verified.json()["data"]["corpus_index"]
    assert corpus_index["state"] == "QUEUED"
    assert corpus_index["scope"] == "CORPUS_HISTORICAL"

    doc_row = (
        db.execute(
            text("""
        SELECT d.source_type, d.evidence_ref, s.scope, t.submission_version_id
        FROM ai.documents d
        JOIN ai.corpus_revisions s ON s.id = d.scope_id
        JOIN ai.targets t ON t.id = d.target_id
        WHERE d.id = :id
    """),
            {"id": corpus_index["document_id"]},
        )
        .mappings()
        .one()
    )
    assert doc_row["source_type"] == "SUBMISSION_VERSION"
    assert doc_row["evidence_ref"] == "VERIFIED_SUBMISSION"
    assert doc_row["scope"] == "CORPUS_HISTORICAL"
    assert str(doc_row["submission_version_id"]) == v2
    assert (
        db.scalar(
            text("SELECT job_type FROM ai.jobs WHERE id = :id"),
            {"id": corpus_index["index_job_id"]},
        )
        == "INDEX_DOCUMENT"
    )
    assert db.scalar(text("SELECT count(*) FROM ai.documents")) == 1


@pytest.mark.skipif(os.environ.get("DATN_AI_PARSER_QA") != "1", reason="requires real parser image")
def test_hybrid_semantic_paraphrase_and_llm_report_end_to_end(
    client, db, similarity_fixture, monkeypatch
):
    setup, assignment, offering, faculty, _, path, _ = similarity_fixture
    source_doc = Document()
    source_doc.add_paragraph(
        "Nhằm nâng cao hiệu quả quản lý hồ sơ, chúng tôi xây dựng hệ thống phần mềm tự động "
        "phát hiện nội dung tương đồng trong quyển đồ án của sinh viên trước khi giảng viên hướng dẫn đánh giá."
    )
    target_doc = Document()
    target_doc.add_paragraph(
        "Để cải thiện hiệu năng lưu trữ thông tin, nhóm phát triển nền tảng công cụ tự động hóa "
        "việc nhận diện văn bản trùng lặp đối với luận văn của người học trước lúc cán bộ hướng dẫn kiểm chứng."
    )
    src_bytes = saved(source_doc)
    tgt_bytes = saved(target_doc)
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.setenv("AI_SEMANTIC_ENABLED", "true")
    monkeypatch.setenv("AI_SEMANTIC_PROVIDER", "local")
    monkeypatch.setenv("AI_LLM_EXPLANATION_ENABLED", "true")

    import app.modules.ai.worker as worker_mod

    monkeypatch.setattr(
        worker_mod,
        "analyze_evidence_with_llm",
        lambda *_args, **_kwargs: (
            {
                "provider": "gemini",
                "model": "gemini-2.5-flash",
                "summary_vi": "Phát hiện đoạn nghi vấn diễn đạt lại cần giảng viên đối chiếu.",
                "items": [
                    {
                        "evidence_index": 0,
                        "classification": "POSSIBLE_PARAPHRASE",
                        "confidence": "medium",
                        "explanation": "Đoạn văn sử dụng từ đồng nghĩa cho quy trình phát hiện trùng lặp.",
                        "requires_human_review": True,
                    }
                ],
            },
            "SUCCEEDED",
        ),
    )

    login(client, setup["faculty"])
    src_up = upload(client, content=src_bytes, name="hybrid_src.docx", mime=DOCX, category="REPORT")
    assert src_up.status_code == 201
    seed = client.post(
        AI + "/corpus/seed",
        headers={"Idempotency-Key": "hybrid-seed-1"},
        json={
            "file_id": src_up.json()["data"]["id"],
            "offering_id": offering,
            "faculty_id": faculty,
            "evidence_ref": "HYBRID_QA",
        },
    )
    assert seed.status_code == 202
    worker = worker_for(db)
    assert worker.run_once()

    login(client, setup["student"])
    tgt_up = upload(client, content=tgt_bytes, name="hybrid_tgt.docx", mime=DOCX, category="REPORT")
    assert tgt_up.status_code == 201
    sub = client.post(path, json={"report_file_id": tgt_up.json()["data"]["id"]})
    assert sub.status_code == 201
    version = sub.json()["data"]["current_version_id"]
    assert worker.run_once()

    view = client.get(f"{VERSION}/{version}/similarity-report").json()["data"]
    report = view["latest_usable_report"]
    assert report["lexical_percent"] == 0
    assert report["semantic_only_percent"] is not None and report["semantic_only_percent"] > 50
    assert report["stages"]["semantic"] == "SUCCEEDED"
    assert report["stages"]["explanation"] == "SUCCEEDED"
    assert report["explanation_source"] == "LLM"
    assert "diễn đạt lại" in report["explanation_summary"]

    matches = client.get(f"{AI}/similarity-reports/{report['report_id']}/matches").json()["data"]
    assert len(matches) >= 1
    assert matches[0]["type"] == "SEMANTIC"
    assert matches[0]["ai_classification"] == "POSSIBLE_PARAPHRASE"
    assert "từ đồng nghĩa" in matches[0]["ai_explanation"]
    assert (
        not {"document_id", "file_id", "source_excerpt", "source_locations", "checksum"}
        & matches[0].keys()
    )


def test_check_scope_external_and_full_breakdown(client, db, similarity_fixture, monkeypatch):
    import app.modules.ai.worker as worker_mod
    from app.modules.ai.external_sources import ExternalCandidate, ExternalRetrievalOutcome

    setup, _, offering, faculty, _, path, _ = similarity_fixture
    shared_acad = (
        "Kiến trúc phát hiện đạo văn tiếng Việt kết hợp chỉ mục Winnowing và so khớp ngữ nghĩa "
        "giúp nâng cao độ chính xác kiểm tra đồ án tốt nghiệp đại học hiện nay."
    )
    shared_net = (
        "Phương pháp trích xuất văn bản học thuật từ tài liệu PDF sử dụng bộ phân tích cô lập "
        "bảo vệ an toàn hệ thống trước tệp đầu vào không tin cậy."
    )
    snippet_only_text = (
        "Đoạn văn bản chỉ xuất hiện trong snippet kết quả tìm kiếm sơ bộ và không được phép tính trùng."
    )
    internal_doc = Document()
    internal_doc.add_paragraph(shared_acad)

    target_doc = Document()
    target_doc.add_paragraph(f"{shared_acad} {shared_net} {snippet_only_text}")

    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.setattr(
        worker_mod,
        "retrieve_external_sources",
        lambda doc, **_kwargs: ExternalRetrievalOutcome(
            candidates=(
                ExternalCandidate(
                    source_category="ACADEMIC",
                    provider="openalex",
                    title="OpenAlex Hybrid Study",
                    authors=("Nguyen A",),
                    published_year=2025,
                    doi="10.1000/ext.1",
                    url="https://openalex.org/W999",
                    canonical_url="https://openalex.org/W999",
                    domain="openalex.org",
                    verification_status="ABSTRACT_VERIFIED",
                    query_text="hybrid",
                    excerpt=shared_acad,
                    full_text=shared_acad,
                ),
                ExternalCandidate(
                    source_category="INTERNET",
                    provider="brave",
                    title="Engineering Note on Isolated Parsing",
                    authors=(),
                    published_year=None,
                    doi=None,
                    url="https://docs.example.org/isolated",
                    canonical_url="https://docs.example.org/isolated",
                    domain="docs.example.org",
                    verification_status="FULL_TEXT_VERIFIED",
                    query_text="isolated",
                    excerpt=shared_net,
                    full_text=shared_net,
                ),
                ExternalCandidate(
                    source_category="INTERNET",
                    provider="brave",
                    title="Unverified Snippet",
                    authors=(),
                    published_year=None,
                    doi=None,
                    url="https://snippet.example.org/only",
                    canonical_url="https://snippet.example.org/only",
                    domain="snippet.example.org",
                    verification_status="SNIPPET_ONLY",
                    excerpt=snippet_only_text,
                    full_text=snippet_only_text,
                ),
            )
        ),
    )

    login(client, setup["faculty"])
    src_up = upload(
        client, content=saved(internal_doc), name="scope_src.docx", mime=DOCX, category="REPORT"
    )
    assert src_up.status_code == 201
    seed = client.post(
        AI + "/corpus/seed",
        headers={"Idempotency-Key": "scope-seed-1"},
        json={
            "file_id": src_up.json()["data"]["id"],
            "offering_id": offering,
            "faculty_id": faculty,
            "evidence_ref": "SCOPE_QA",
        },
    )
    assert seed.status_code == 202
    worker = worker_for(db)
    assert worker.run_once()

    login(client, setup["student"])
    tgt_up1 = upload(
        client, content=saved(target_doc), name="scope_tgt1.docx", mime=DOCX, category="REPORT"
    )
    assert tgt_up1.status_code == 201
    sub1 = client.post(path, json={"report_file_id": tgt_up1.json()["data"]["id"]})
    assert sub1.status_code == 201
    v1 = sub1.json()["data"]["current_version_id"]
    assert worker.run_once()

    rep_internal = client.get(f"{VERSION}/{v1}/similarity-report").json()["data"][
        "latest_usable_report"
    ]
    assert rep_internal["check_scope"] == "INTERNAL"
    assert rep_internal["source_breakdown"]["internal_percent"] > 0
    assert rep_internal["source_breakdown"]["external_percent"] is None

    # Faculty rechecks v1 with EXTERNAL scope -> checks only academic & internet sources
    login(client, setup["faculty"])
    rec = client.post(
        AI + "/similarity-checks/recheck",
        headers={"Idempotency-Key": "scope-recheck-ext"},
        json={
            "version_ids": [v1],
            "reason": "Kiểm tra nguồn học thuật và Internet",
            "check_scope": "EXTERNAL",
        },
    )
    assert rec.status_code == 202
    assert worker.run_once()

    rep_ext = client.get(f"{VERSION}/{v1}/similarity-report").json()["data"][
        "latest_usable_report"
    ]
    assert rep_ext["check_scope"] == "EXTERNAL"
    assert rep_ext["source_breakdown"]["internal_percent"] is None
    assert rep_ext["source_breakdown"]["academic_percent"] > 0
    assert rep_ext["source_breakdown"]["internet_percent"] > 0
    ext_matches = client.get(f"{AI}/similarity-reports/{rep_ext['report_id']}/matches").json()[
        "data"
    ]
    assert {m["source_category"] for m in ext_matches} == {"ACADEMIC", "INTERNET"}
    assert all(m["source_url"] != "https://snippet.example.org/only" for m in ext_matches)
    assert all(m["source_url"] and m["public_source_excerpt"] for m in ext_matches)
    assert all(
        not {"document_id", "file_id", "source_excerpt", "source_locations", "checksum"} & m.keys()
        for m in ext_matches
    )

    # New submission under AI_DEFAULT_OFFICIAL_SCOPE=FULL uses Interval Union (never > 100%)
    monkeypatch.setenv("AI_DEFAULT_OFFICIAL_SCOPE", "FULL")
    login(client, setup["student"])
    tgt_up2 = upload(
        client, content=saved(target_doc), name="scope_tgt2.docx", mime=DOCX, category="REPORT"
    )
    assert tgt_up2.status_code == 201
    sub2 = client.post(path, json={"report_file_id": tgt_up2.json()["data"]["id"]})
    assert sub2.status_code == 201
    v2 = sub2.json()["data"]["current_version_id"]
    assert worker.run_once()

    rep_full = client.get(f"{VERSION}/{v2}/similarity-report").json()["data"][
        "latest_usable_report"
    ]
    bd = rep_full["source_breakdown"]
    assert rep_full["check_scope"] == "FULL"
    assert bd["internal_percent"] > 0
    assert bd["academic_percent"] > 0
    assert bd["internet_percent"] > 0
    assert bd["overall_percent"] <= 100.0
    # Internal and Academic match the identical first sentence -> overall_percent equals external_percent, not internal+external!
    assert bd["overall_percent"] == pytest.approx(bd["external_percent"], abs=0.05)
