"""Report projections with live freshness and source redaction."""

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.ai.access import (
    DETAIL_ROLES,
    enabled,
    missing,
    require_role,
    role_for,
    version_scope,
)
from app.modules.ai.corpus import Corpus
from app.modules.ai.document import ParserError

REPORT = """
SELECT r.*,t.assignment_id,t.owner_id,t.faculty_id,t.offering_id,t.submission_version_id,
       t.expires_at AS target_expiry,t.checksum,a.advisor_id,
       t.file_id,tfile.status AS file_status,tfile.scanned_at,tfile.sha256 AS current_checksum,
       snap.eligible_count,snap.pending_count,snap.failed_count,snap.created_at AS snapshot_at,
       snap.expires_at AS snapshot_expiry,snap.active_revision,snap.historical_revision,
       ac.revision AS current_active,hi.revision AS current_historical
FROM ai.similarity_reports r JOIN ai.targets t ON t.id=r.target_id
JOIN public.thesis_assignments a ON a.id=t.assignment_id
JOIN public.course_enrollments current_enrollment ON current_enrollment.id=a.enrollment_id
    AND current_enrollment.student_id=t.owner_id
JOIN public.course_offerings current_offering ON current_offering.id=a.offering_id
    AND current_offering.id=t.offering_id AND current_offering.faculty_id=t.faculty_id
JOIN public.files tfile ON tfile.id=t.file_id
JOIN ai.corpus_snapshots snap ON snap.id=r.snapshot_id
JOIN ai.corpus_revisions ac ON ac.id=snap.active_scope_id
JOIN ai.corpus_revisions hi ON hi.id=snap.historical_scope_id
"""

SNAPSHOT_SOURCES_ALLOWED = """
    NOT EXISTS(
        SELECT 1 FROM ai.snapshot_members m JOIN ai.documents d ON d.id=m.document_id
        LEFT JOIN ai.targets st ON st.id=d.target_id
        JOIN public.files sf ON sf.id=coalesce(st.file_id,d.seed_file_id)
        WHERE m.snapshot_id=snap.id AND (d.revoked_at IS NOT NULL OR NOT d.active
           OR d.expires_at<=clock_timestamp() OR st.expires_at<=clock_timestamp()
           OR d.published_revision<>m.index_revision OR sf.sha256<>m.checksum
           OR sf.status<>'READY' OR sf.scanned_at IS NULL
           OR (NOT CAST(:allow_all AS boolean) AND m.checksum<>ALL(CAST(:allow AS text[]))))
    )
"""


def summary_job(row):
    data = {
        key: row[key]
        for key in (
            "id",
            "status",
            "job_type",
            "generation",
            "progress",
            "error_code",
            "attempts",
            "created_at",
            "finished_at",
        )
    }
    if "original_name" in row:
        data["original_name"] = row["original_name"]
    return data


def target_allowed(policy, row):
    try:
        policy.require_checksum(row["checksum"])
    except ParserError:
        missing()


def fetch_report(db, principal, report_id, roles=DETAIL_ROLES):
    policy = enabled(db)
    require_role(principal, *roles)
    row = db.execute(text(REPORT + " WHERE r.id=:id"), {"id": report_id}).mappings().one_or_none()
    if not row:
        missing()
    role = role_for(db, principal, row, row["submission_version_id"], roles=roles)
    target_allowed(policy, row)
    return row, role


def freshness(db, row):
    policy = enabled(db)
    # Re-read lifecycle in the statement that verifies the snapshot's membership.
    state = db.execute(
        text(f"""
        SELECT snap.expires_at>clock_timestamp() AS unexpired,
            t.expires_at>clock_timestamp() AND f.status='READY' AND f.scanned_at IS NOT NULL
                AND f.sha256=t.checksum AS target_ok,
            ac.revision=snap.active_revision AND hi.revision=snap.historical_revision AS same_revision,
            {SNAPSHOT_SOURCES_ALLOWED} AS sources_ok
        FROM ai.corpus_snapshots snap JOIN ai.targets t ON t.id=snap.target_id
        JOIN public.files f ON f.id=t.file_id
        JOIN ai.corpus_revisions ac ON ac.id=snap.active_scope_id
        JOIN ai.corpus_revisions hi ON hi.id=snap.historical_scope_id
        WHERE snap.id=:snapshot
    """),
        {
            "snapshot": row["snapshot_id"],
            "allow": sorted(policy.ai_parser_qa_checksums),
            "allow_all": policy.ai_allow_all_dev_files,
        },
    ).one()
    redacted = not (state.unexpired and state.sources_ok and state.target_ok)
    return ("FRESH" if not redacted and state.same_revision else "STALE"), redacted


def _local_explanation(row, fresh: str, redacted: bool) -> str:
    if redacted:
        return "Một số nguồn đối chiếu đã bị thu hồi hoặc hết hạn nên bằng chứng và tỷ lệ tạm thời bị ẩn."
    check_scope = row.get("check_scope") or "INTERNAL"
    eligible_sources = int(row["eligible_count"] or 0)
    if check_scope == "INTERNAL" and eligible_sources == 0:
        return "Kho đối chiếu chưa có nguồn hợp lệ tại thời điểm kiểm tra; vui lòng nạp thêm nguồn vào kho."
    pct = float(row["lexical_percent"] or 0.0)
    matched = int(row["matched_tokens"] or 0)
    eligible = int(row["eligible_tokens"] or 0)
    level = (
        "Mức tương đồng từ vựng cao, cần kiểm tra kỹ các đoạn trùng khớp."
        if pct >= 30.0
        else "Mức tương đồng trung bình, nên rà soát trích dẫn và các đoạn trùng."
        if pct >= 15.0
        else "Mức tương đồng từ vựng thấp."
    )
    scope_label = {
        "INTERNAL": f"trên {eligible_sources} nguồn nội bộ",
        "EXTERNAL": "trên các nguồn học thuật và Internet",
        "FULL": f"trên {eligible_sources} nguồn nội bộ và nguồn ngoài",
    }.get(check_scope, f"trên {eligible_sources} nguồn")
    parts = [
        f"Tỷ lệ tương đồng tổng hợp {pct:.2f}% ({matched}/{eligible} token {scope_label}). {level}"
    ]
    sem_pct = row.get("semantic_only_percent")
    sem_tok = row.get("semantic_only_tokens")
    if sem_pct is not None and float(sem_pct) > 0:
        parts.append(
            f"Phát hiện thêm {float(sem_pct):.2f}% ({int(sem_tok or 0)} token) nghi vấn diễn đạt lại về mặt ngữ nghĩa."
        )
    warnings = row["warnings"] or []
    if any(str(w).startswith("OCR_APPLIED:") for w in warnings):
        parts.append("Đã áp dụng PaddleOCR để trích xuất trang PDF scan.")
    if fresh == "STALE":
        parts.append("Kho đối chiếu đã thay đổi từ sau lần kiểm tra này, nên kiểm tra lại.")
    return " ".join(parts)


def project(db, row, role):
    fresh, redacted = freshness(db, row)
    conclusion = (
        db.execute(
            text("""
        SELECT id,created_at FROM ai.similarity_reviews
        WHERE report_id=:id AND action_type='FACULTY_CONCLUSION'
        ORDER BY created_at DESC,id DESC LIMIT 1
    """),
            {"id": row["id"]},
        )
        .mappings()
        .one_or_none()
    )
    verification = (
        "NEEDS_REVIEW" if fresh == "STALE" else ("REVIEWED" if conclusion else "PENDING_REVIEW")
    )
    data = {
        "report_id": row["id"],
        "version_id": row["submission_version_id"],
        "generation": row["generation"],
        "lexical_percent": None if redacted else row["lexical_percent"],
        "semantic_only_percent": None if redacted else row.get("semantic_only_percent"),
        "freshness": fresh,
        "redacted": redacted,
        "lexical_status": row["stage_statuses"].get("lexical"),
        "review_state": verification,
    }
    if role == "PANEL":
        return {key: value for key, value in data.items() if key not in {"report_id", "generation"}}
    exp_payload = row.get("explanation_payload") if not redacted else None
    has_llm_summary = isinstance(exp_payload, dict) and bool(exp_payload.get("summary_vi"))
    data.update(
        coverage={} if redacted else row["coverage"],
        warnings=["SOURCE_RESTRICTED"] if redacted else row["warnings"],
        stages=row["stage_statuses"],
        snapshot_at=row["snapshot_at"],
        revisions={"active": row["active_revision"], "historical": row["historical_revision"]},
        eligible_sources=None if redacted else row["eligible_count"],
        pending_sources=None if redacted else row["pending_count"],
        failed_sources=None if redacted else row["failed_count"],
        eligible_tokens=None if redacted else row["eligible_tokens"],
        matched_tokens=None if redacted else row["matched_tokens"],
        semantic_only_tokens=None if redacted else row.get("semantic_only_tokens"),
        excluded_tokens=None if redacted else row["excluded_tokens"],
        conclusion=dict(conclusion) if conclusion and not redacted else None,
        explanation_summary=(
            exp_payload["summary_vi"]
            if has_llm_summary
            else _local_explanation(row, fresh, redacted)
        ),
        explanation_source="LLM" if has_llm_summary else "TEMPLATE",
        explanation_provider=exp_payload.get("provider") if has_llm_summary else None,
        disclaimer="Kết quả hỗ trợ đối chiếu, không thay kết luận học vụ.",
        check_scope=row.get("check_scope") or "INTERNAL",
        source_breakdown=None if redacted else row.get("source_breakdown"),
    )
    return data


def report_view(db, principal, report_id):
    row, role = fetch_report(db, principal, report_id)
    data = project(db, row, role)
    data["reviews"] = (
        []
        if data["redacted"]
        else [
            dict(review)
            for review in db.execute(
                text("""
            SELECT id,actor_role,action_type,content,supersedes_id,created_at
            FROM ai.similarity_reviews WHERE report_id=:id ORDER BY created_at,id LIMIT 100
        """),
                {"id": report_id},
            ).mappings()
        ]
    )
    return data


def version_view(db, principal, version_id, page=None):
    policy = enabled(db)
    roles = DETAIL_ROLES + (() if page else ("PANEL",))
    require_role(principal, *roles)
    scope = version_scope(db, version_id)
    role = role_for(db, principal, scope, version_id, roles=roles)
    target = (
        db.execute(
            text("""
        SELECT id,checksum FROM ai.targets WHERE submission_version_id=:version
    """),
            {"version": version_id},
        )
        .mappings()
        .one_or_none()
    )
    if target is None:
        if role == "PANEL":
            return {"version_id": version_id, "state": "NOT_RUN"}
        return (
            ([], 0)
            if page
            else {
                "version_id": version_id,
                "latest_attempt": None,
                "latest_usable_report": None,
                "concluded_report": None,
                "state": "POLICY_BLOCKED",
                "verify_requires_review": (
                    policy.ai_require_review_before_verify if role == "FACULTY" else False
                ),
            }
        )
    target_allowed(policy, target)
    args = {"target": target["id"]}
    if page:
        total = db.scalar(
            text("SELECT count(*) FROM ai.similarity_reports WHERE target_id=:target"), args
        )
        rows = db.execute(
            text(
                REPORT
                + """
            WHERE r.target_id=:target ORDER BY r.generation DESC LIMIT :size OFFSET :offset
        """
            ),
            {**args, "size": page.page_size, "offset": page.offset},
        ).mappings()
        return [project(db, row, role) for row in rows], total
    usable = (
        db.execute(
            text(
                REPORT
                + """
        WHERE r.target_id=:target AND r.lexical_percent IS NOT NULL
        ORDER BY r.generation DESC LIMIT 1
    """
            ),
            args,
        )
        .mappings()
        .one_or_none()
    )
    if role == "PANEL":
        return (
            project(db, usable, role) if usable else {"version_id": version_id, "state": "PENDING"}
        )
    latest = (
        db.execute(
            text("""
        SELECT * FROM ai.jobs WHERE target_id=:target ORDER BY generation DESC LIMIT 1
    """),
            args,
        )
        .mappings()
        .one_or_none()
    )
    concluded = (
        db.execute(
            text(
                REPORT
                + """
        WHERE r.target_id=:target AND EXISTS(SELECT 1 FROM ai.similarity_reviews v
                WHERE v.report_id=r.id AND v.action_type='FACULTY_CONCLUSION')
        ORDER BY r.generation DESC LIMIT 1
    """
            ),
            args,
        )
        .mappings()
        .one_or_none()
    )
    return {
        "version_id": version_id,
        "latest_attempt": summary_job(latest) if latest else None,
        "latest_usable_report": project(db, usable, role) if usable else None,
        "concluded_report": project(db, concluded, role) if concluded else None,
        "verify_requires_review": policy.ai_require_review_before_verify
        if role == "FACULTY"
        else False,
    }


def matches(db, row, page, *, match_type=None, source_label=None, source_category=None):
    # Corpus revoke/publish uses the same transaction-scoped advisory lock.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,41770102))"),
        {"scope": f"datn-ai-corpus:{row['faculty_id']}"},
    )
    _, redacted = freshness(db, row)
    if redacted:
        return [], 0
    args = {
        "report": row["id"],
        "kind": match_type,
        "label": source_label,
        "category": source_category,
    }
    sql = """
        SELECT m.id,m.match_type,m.alignment_score,m.target_span,m.positions,m.matched_tokens,
               'Nguon-' || substr(encode(digest(m.report_id::text || ':' || m.document_id::text,'sha256'),'hex'),1,16) AS label,
               'INTERNAL'::text AS source_category,
               NULL::text AS source_title,
               NULL::text AS source_url,
               NULL::text AS source_doi,
               NULL::text AS source_domain,
               NULL::text AS source_provider,
               NULL::text AS verification_status,
               NULL::text AS public_source_excerpt
        FROM ai.similarity_matches m WHERE m.report_id=:report
          AND (CAST(:kind AS text) IS NULL OR m.match_type=:kind)
        UNION ALL
        SELECT em.id,em.match_type,em.alignment_score,em.target_span,em.positions,em.matched_tokens,
               'Ext-' || substr(encode(digest(em.report_id::text || ':' || es.id::text,'sha256'),'hex'),1,16) AS label,
               es.source_category,
               es.title AS source_title,
               es.url AS source_url,
               es.doi AS source_doi,
               es.domain AS source_domain,
               es.provider AS source_provider,
               es.verification_status,
               em.source_excerpt AS public_source_excerpt
        FROM ai.external_matches em
        JOIN ai.external_sources es ON es.id=em.external_source_id
        WHERE em.report_id=:report
          AND (CAST(:kind AS text) IS NULL OR em.match_type=:kind)
    """
    selected = (
        "SELECT * FROM (" + sql + ") AS evidence "
        "WHERE (CAST(:label AS text) IS NULL OR label=:label) "
        "AND (CAST(:category AS text) IS NULL OR source_category=:category)"
    )
    total = db.scalar(text("SELECT count(*) FROM (" + selected + ") AS visible"), args)
    rows = db.execute(
        text(selected + " ORDER BY id LIMIT :size OFFSET :offset"),
        {**args, "size": page.page_size, "offset": page.offset},
    ).mappings()
    return [
        {
            "id": item["id"],
            "type": item["match_type"],
            "alignment_score": item["alignment_score"],
            "source_label": item["label"],
            "source_category": item["source_category"],
            "source_title": item["source_title"],
            "source_url": item["source_url"],
            "source_doi": item["source_doi"],
            "source_domain": item["source_domain"],
            "source_provider": item["source_provider"],
            "verification_status": item["verification_status"],
            "public_source_excerpt": item["public_source_excerpt"],
            "target_token_span": [item["target_span"].lower, item["target_span"].upper],
            "target_intervals": item["positions"].get("target_intervals", []),
            "target_locations": item["positions"].get("target_locations", []),
            "target_excerpt": item["positions"].get("target_excerpt"),
            "matched_tokens": item["matched_tokens"],
            "ai_classification": item["positions"].get("ai_classification"),
            "ai_confidence": item["positions"].get("ai_confidence"),
            "ai_explanation": item["positions"].get("ai_explanation"),
        }
        for item in rows
    ], total


def require_verify(db, principal, current_version, payload):
    policy = enabled(db)
    if payload.expected_version_id != current_version or not payload.expected_report_id:
        raise DomainError(
            409, "AI_VERSION_MISMATCH", "Phiên bản đã thay đổi hoặc chưa được xác nhận"
        )
    row, role = fetch_report(db, principal, payload.expected_report_id, roles=("FACULTY",))
    if row["submission_version_id"] != current_version:
        raise DomainError(409, "AI_VERSION_MISMATCH", "Báo cáo không thuộc phiên bản hiện tại")
    corpus = Corpus(db, principal, row["id"])
    corpus._lock(row["faculty_id"])
    expected = {"active": row["active_revision"], "historical": row["historical_revision"]}
    latest = db.scalar(
        text("SELECT max(generation) FROM ai.jobs WHERE target_id=:id"), {"id": row["target_id"]}
    )
    projected = project(db, row, role)
    target_allowed(policy, row)
    if (
        payload.expected_generation != row["generation"]
        or latest != row["generation"]
        or payload.expected_revisions != expected
        or projected["freshness"] != "FRESH"
        or projected["review_state"] != "REVIEWED"
        or projected["lexical_status"] != "SUCCEEDED"
        or projected["lexical_percent"] is None
    ):
        raise DomainError(
            409, "AI_REVIEW_REQUIRED", "Cần báo cáo đầy đủ còn hiệu lực và kết luận của Khoa"
        )
    return row["id"]
