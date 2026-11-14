"""Refresh descriptions and link verified backend evidence, without claiming full V1 acceptance."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "docs/nguon/Bao_cao_Thuc_tap_Do_an_Tot_nghiep_v1_2.md").read_text(
    encoding="utf-8"
)
ids = list(dict.fromkeys(re.findall(r"\b(?:UC|TC)-\d+\b", source)))
evidence = {
    "TC-69": "test_eligibility_override_reason_and_student_ownership + test_eligibility_workflow.py + academic-smoke.mjs: CSV/XLSX API, UI PENDING→OVERRIDDEN→enrollment PASS",
    "TC-86": "test_second_offering_reuses_official_user_and_keeps_attempt_history",
    "TC-32": "test_nonexistent_and_invited_have_same_login_error + test_wrong_password_persists_lockout",
    "TC-36": "test_forgot_reset_smtp_real_one_time_and_revoke",
    "TC-37": "test_expired_and_wrong_purpose_action_tokens_rejected + test_forgot_reset_smtp_real_one_time_and_revoke",
    "TC-40": "test_profile_whitelist_settings_and_no_virtual_fields + Edge profile-save",
    "TC-41": "test_profile_whitelist_settings_and_no_virtual_fields (extra=forbid)",
    "TC-43": "test_email_change_verifies_new_mailbox_and_revokes",
    "TC-46": "test_refresh_rotation_reuse_revokes_family",
    "TC-47": "test_role_status_and_authz_version_rechecked",
    "TC-83": "test_login_me_logout_is_real_and_revokes_immediately",
    "TC-84": "test_role_status_and_authz_version_rechecked (backend); UI multi-tab chưa E2E",
}
partial = {
    "UC-16": "test_internship_grade_approval.py/test_grade_approval_concurrency.py + internship-grade-approval-smoke: verified sources/policy CAS/manual TT/reason/history/one real concurrent approval/hidden SV PASS; correction/rubric/partner/full grading publication chưa nghiệm thu",
    "TC-11": "test_company_verification.py + company-verification-smoke.mjs: phiếu SV PENDING/NULL, Khoa đối chiếu score/reason/signer/CAS rồi VERIFIED, không tạo TT/công bố; grading_protection chặn nguồn đã dùng. Chưa API phê duyệt/khóa TT và correction.",
    "TC-12": "test_internship_submissions.py + internship-submission-smoke.mjs: 3 tài liệu/file_id/phiếu PENDING điểm NULL/review/version-history PASS; chưa chấm TT và partner flow",
    "UC-11": "test_external_requests.py + external-company-smoke.mjs: enrollment/READY file_id/consent-version/submit/list/replacement-history; còn kiểm race độc lập và nghiệm thu toàn luồng TT",
    "UC-12": "test_external_requests.py + external-company-smoke.mjs: FACULTY scope, VERIFYING/reason/revision, APPROVED mới tạo EXTERNAL placement, notifications; còn kiểm concurrency độc lập",
    "TC-70": "test_student_cvs.py: FAILED không được liên kết CV; test_files.py + student-cvs-smoke.mjs kiểm bytes/scan/READY/owner/download PASS. Chưa kiểm hết trạng thái/file form nghiệp vụ V1.",
    "UC-01": "test_role_management.py + admin-access/invited-login smoke: role/scope/time/invite/revoke-session/notification và CAS 2connection PASS; chưa mọi auth form/8role/multi-tab/rapid reload",
    "UC-34": "test_admin_pagination.py + admin-pagination-smoke.mjs: audit/search/filter/page PASS; backup/restore và lưu trữ vận hành còn thiếu",
    "UC-03": "test_student_accounts/student_profiles/staff_profiles + bulk/student/staff smoke: SV và staff create/read/edit/validity/audit PASS; role management/chuyển lớp/khoa/bulk staff còn thiếu",
    "UC-02": "test_academic.py + test_catalog_changes.py + academic/catalog smoke: CRUD danh mục có reason/scope/FK/revision và 2 connection PASS, offering/policy PASS; các luồng Phase2 khác còn thiếu",
}
out = [
    "# Ma trận nghiệm thu V1.2",
    "",
    "BACKEND_PASS chỉ có nghĩa testcase backend chỉ định đã chạy, chưa nghiệm thu trọn V1 hay browser đủ role. TODO vẫn bắt buộc triển khai. Mapping màn hình/action/API/SQL/role trong docs/architecture, test cụ thể ở backend/tests và tests/e2e.",
    "",
    "| ID | Đặc tả từ tài liệu | Trạng thái | Bằng chứng |",
    "|---|---|---|---|",
]
for code in ids:
    row = re.search(r"(?m)^\s*" + re.escape(code) + r"\s+([^\n]+)", source)
    if not row:
        row = re.search(r"(?m)^.*\b" + re.escape(code) + r"\b[^\n]*", source)
    desc = re.sub(
        r"\s+", " ", row[1] if row and row.lastindex else row[0] if row else code
    ).replace("|", "/")[:400]
    status = (
        "BACKEND_PASS"
        if code in evidence
        else "IN_PROGRESS"
        if code in partial
        or code in {"UC-01", "UC-37", "UC-38", "UC-39", "UC-40", "TC-31", "TC-42"}
        else "TODO"
    )
    out.append(
        f"| {code} | {desc} | {status} | {evidence.get(code, partial.get(code, 'Còn thiếu testcase đầy đủ/E2E' if status == 'IN_PROGRESS' else 'Chưa triển khai/kiểm thử backend'))} |"
    )
(ROOT / "docs/testing/acceptance-matrix.md").write_text(
    "\n".join(out) + "\n", encoding="utf-8"
)
print(f"Updated {len(ids)} acceptance references")
