"""Generate traceable Phase 0 inventories without importing the frontend mock runtime."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / "docs/architecture"
SOURCE = ROOT / "frontend/src"
SQL = (ROOT / "docs/nguon/DA.sql").read_text(encoding="utf-8")
REPORT = (ROOT / "docs/nguon/Bao_cao_Thuc_tap_Do_an_Tot_nghiep_v1_2.md").read_text(
    encoding="utf-8"
)
TABLES = dict(re.findall(r"CREATE TABLE (\w+) \((.*?)\n\);", SQL, re.DOTALL))
DOMAIN = {
    "auth": "users roles user_roles auth_sessions auth_action_tokens user_settings student_profiles staff_profiles enterprise_members",
    "admin": "users roles user_roles audit_logs approval_events",
    "grades": "academic_terms course_offerings course_enrollments grading_policies student_eligibility_checks final_grades grade_appeals grade_change_requests",
    "internships": "enterprises enterprise_partnerships enterprise_members internship_postings student_cvs internship_applications external_company_requests internship_placements internship_submissions internship_evidences company_evaluations internship_grades files",
    "theses": "thesis_topics topic_proposals topic_proposal_versions thesis_assignments thesis_milestones weekly_reports weekly_report_versions weekly_report_evidences weekly_reviews revision_requests thesis_submissions thesis_submission_versions advisor_evaluations reviewer_assignments reviewer_evaluations thesis_grades",
    "defenses": "defense_panels panel_members defense_schedules council_scores council_score_items defense_minutes",
    "notifications": "notifications (dashboard: aggregate theo role/scope; xem domain tương ứng)",
}


def flat(value: str) -> str:
    return re.sub(r"\s+", " ", value).replace("|", "\\|").strip()


def main() -> None:
    ARCH.mkdir(parents=True, exist_ok=True)
    # Read every text source, including mocks, validators, guards and components.
    files = sorted(p for p in SOURCE.rglob("*") if p.is_file())
    texts = {p: p.read_text(encoding="utf-8") for p in files}
    calls: dict[str, dict[str, str]] = {}
    lines = [
        "# Ma trận contract frontend → backend",
        "",
        "Sinh từ source hiện có; các cột SQL là domain cần đối chiếu, không phải khẳng định API đã triển khai. Toàn bộ API nghiệp vụ: TODO tại baseline.",
        "",
        "| Module/function | Method/path | Chữ ký payload | Response TS | Vai trò | SQL domain | Phụ lục G | Cần sửa FE |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for p, text in texts.items():
        if p.name != "api.ts" or "features" not in p.parts:
            continue
        module = p.parent.name
        chunks = re.split(r"\n  async ", text)[1:]
        for chunk in chunks:
            name = chunk.split("(", 1)[0]
            method = re.search(r"apiClient\.(get|post|patch|put|delete)", chunk)
            route = re.search(r"['`\"](/[^'`\"]+)['`\"]", chunk)
            if not method or not route:
                raise RuntimeError(f"Cannot inventory {p}:{name}")
            signature = flat(chunk.split("{\n    ", 1)[0])
            response = re.search(r"apiClient\.\w+\s*(<.*?>)?\s*\(", chunk, re.DOTALL)
            role = {
                "auth": "PUBLIC/OWNER",
                "admin": "ADMIN",
                "grades": "TRAINING/STUDENT_OWNER",
                "defenses": "FACULTY/PANEL/STUDENT_OWNER",
                "internships": "STUDENT/ENTERPRISE_OWNER/FACULTY",
                "theses": "STUDENT/ADVISOR/REVIEWER/FACULTY",
                "notifications": "LOGIN + scope",
            }[module]
            path = route[1]
            appendix = (
                "Có họ endpoint"
                if any(
                    part
                    in REPORT[
                        REPORT.index("# PHỤ LỤC G.") : REPORT.index("# PHỤ LỤC H.")
                    ]
                    for part in [path.split("${")[0].rstrip("/`)")]
                )
                else "Bổ sung FE; cần soát"
            )
            gap = "DTO/UUID/scopes/errors; kiểm chứng khi triển khai"
            if any(x in signature for x in ["file_name", "Metadata", "make_default"]):
                gap = "BẮT BUỘC: bytes multipart/file_id; không nhận metadata giả"
            if name in [
                "createOffering",
                "createPanel",
                "importEnrollments",
                "assignReviewer",
            ]:
                gap = "BẮT BUỘC: offering/term/faculty/version và validation thiếu"
            info = {
                "module": module,
                "method": method[1].upper(),
                "path": path,
                "tables": DOMAIN[module],
            }
            calls[f"{module}Api.{name}"] = info
            lines.append(
                f"| {module}.{name} | {info['method']} `{path}` | `{signature}` | `{flat(response[1] or 'void') if response else 'xem source'}` | {role} | {DOMAIN[module]} | {appendix} | {gap} |"
            )
    assert len(calls) == 89, len(calls)
    (ARCH / "api-contract-matrix.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    screen = [
        "# Bản đồ 50 màn hình (đóng băng UI)",
        "",
        "Giữ layout/CSS/routes. Tên action trích từ handler và nhãn nút; function API là tham chiếu trực tiếp trong source. SQL dưới đây là tập domain liên quan, cần thu hẹp tới từng query trong test nghiệm thu.",
        "",
        "| Màn hình | Role/route | Đọc/gọi API | Action/biểu mẫu | SQL domain | Trạng thái |",
        "|---|---|---|---|---|---|",
    ]
    router = (SOURCE / "app/router.tsx").read_text(encoding="utf-8")
    pages = sorted(p for p in texts if "pages" in p.parts and p.suffix == ".tsx")
    for p in pages:
        text = texts[p]
        refs = sorted(set(re.findall(r"\b(\w+Api\.\w+)\s*\(", text)))
        actions = sorted(
            set(
                re.findall(
                    r"(?:const|function)\s+((?:handle|on|submit|save|confirm)\w*)", text
                )
            )
        )
        labels = [
            flat(x)
            for x in re.findall(r"<Button\b[^>]*>([^<{}]+)</Button>", text, re.DOTALL)
        ]
        route = re.search(r"path: '([^']+)', element: <" + p.stem, router)
        domains = sorted({calls[x]["tables"] for x in refs if x in calls})
        role = p.parent.name.upper()
        screen.append(
            f"| `{p.relative_to(ROOT).as_posix()}` | {role} `{route[1] if route else 'xem router'}` | {', '.join(refs) or 'Không gọi API trực tiếp'} | {', '.join(actions + labels) or 'Chỉ đọc/chuyển trang; xem JSX'} | {'; '.join(domains) or 'Không có; kiểm placeholder/local state'} | TODO: API thật; UI gốc có mock |"
        )
    assert len(pages) == 50
    (ARCH / "frontend-screen-map.md").write_text(
        "\n".join(screen) + "\n", encoding="utf-8"
    )
    schema = [
        "# Mapping schema gốc V1.2",
        "",
        "DA.sql: 57 bảng; không sửa DDL, không seed dữ liệu nghiệp vụ. Kiểu SQL, FK, CHECK, partial index, exclusion và trigger được giữ trong baseline. Các view DTO phải JOIN, không thêm cột chỉ để khớp mock.",
        "",
        "| Bảng | Cột vật lý (định nghĩa gốc) | JOIN/aggregate cần đối chiếu |",
        "|---|---|---|",
    ]
    for table, body in TABLES.items():
        fields = [
            flat(line).rstrip(",")
            for line in body.splitlines()
            if re.match(r"\s{4}[a-z]\w*\s+[A-Z]", line)
        ]
        fks = sorted(set(re.findall(r"REFERENCES (\w+)\((\w+)\)", body)))
        schema.append(
            f"| {table} | {'; '.join(fields)} | {', '.join(t + '.' + c for t, c in fks) or 'Tra cứu trực tiếp/aggregate theo scope'} |"
        )
    assert len(TABLES) == 57
    schema += [
        "",
        "## Trường derive / chưa tồn tại",
        "",
        "- users.full_name: JOIN student_profiles/staff_profiles; người chưa có profile dùng username như nhãn tài khoản, không bịa họ tên.",
        "- student_profiles.class_code/program_name/faculty_name/cohort: JOIN student_classes → programs → faculties.",
        "- staff_profiles.faculty_name/current_supervisions: JOIN faculties và COUNT thesis_assignments ACTIVE theo advisor_id.",
        "- internship_postings.remaining_quota: quota trừ RESERVED còn hạn, STUDENT_CONFIRMED và CONFIRMED_BY_FACULTY; khóa posting khi mutation.",
        "- student_cvs.is_default: không có; cần quyết định migration nhỏ nếu giữ thao tác chọn mặc định, chưa triển khai.",
        "- user_settings.thesis_deadline_notifications: không có; bỏ option FE hoặc quyết định migration riêng, không giả lưu.",
        "- student_profiles.gpa/accumulated_credits: không có và không làm nguồn eligibility; chỉ student_eligibility_checks.",
        "- Enum lệch: partnership VERIFYING; application SUBMITTED/SCREENING/ACCEPTED; proposal FACULTY_APPROVED/REVISION; weekly APPROVED/REJECTED là review decision, không phải master status.",
        "- Bản version current dùng FK composite, không được sửa submitted version. UUID mọi ID; Decimal mọi điểm.",
        "- Chưa tạo migration mở rộng nghiệp vụ; mọi thay đổi phải có lý do riêng trong gap-decisions.md.",
    ]
    (ARCH / "schema-mapping.md").write_text("\n".join(schema) + "\n", encoding="utf-8")
    manifest = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in files
    }
    for p in (ROOT / "docs/nguon").rglob("*"):
        if p.is_file():
            manifest[p.relative_to(ROOT).as_posix()] = hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
    (ARCH / "baseline-sha256.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"Inventory: {len(files)} source files, {len(pages)} pages, {len(calls)} API calls, {len(TABLES)} tables"
    )


if __name__ == "__main__":
    main()
