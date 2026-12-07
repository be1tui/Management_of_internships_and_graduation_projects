"""Service phân công GVHD tự động theo GPA, CV và hồ sơ sinh viên."""

import io
import json
import re
import unicodedata
from uuid import UUID

from docx import Document
from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal, lock_actor
from app.modules.files import storage
from app.modules.internships.external_service import faculty_scope

TIER_ORDER: tuple[str, ...] = (
    "EXCELLENT",
    "GOOD",
    "FAIR",
    "AVERAGE",
    "WEAK",
    "UNKNOWN",
)

TIER_LABELS: dict[str, str] = {
    "EXCELLENT": "Xuất sắc",
    "GOOD": "Giỏi",
    "FAIR": "Khá",
    "AVERAGE": "Trung bình",
    "WEAK": "Yếu",
    "UNKNOWN": "Chưa cập nhật",
}

MAX_CV_BYTES = 10 * 1024 * 1024
MAX_CV_PAGES = 10
MAX_CV_CHARS = 30_000
DEFAULT_MAX_SUPERVISIONS = 15


def resolve_staff_max_supervisions(raw_max: int | None) -> int:
    """Trả về hạn mức hướng dẫn riêng của GVHD hoặc mặc định 15 SV nếu Khoa chưa phân."""
    return int(raw_max) if raw_max is not None else DEFAULT_MAX_SUPERVISIONS

DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ai_ml": (
        "ai",
        "machine learning",
        "deep learning",
        "nlp",
        "computer vision",
        "llm",
        "pytorch",
        "tensorflow",
        "scikit-learn",
        "keras",
        "langchain",
        "rag",
        "tri tue nhan tao",
        "hoc may",
        "hoc sau",
        "xu ly ngon ngu tu nhien",
        "thi giac may tinh",
    ),
    "data": (
        "data science",
        "data engineering",
        "data analysis",
        "big data",
        "bi",
        "analytics",
        "etl",
        "spark",
        "hadoop",
        "sql",
        "postgresql",
        "mysql",
        "mongodb",
        "power bi",
        "tableau",
        "pandas",
        "numpy",
        "phan tich du lieu",
        "khoa hoc du lieu",
    ),
    "web": (
        "web",
        "react",
        "reactjs",
        "angular",
        "vue",
        "nextjs",
        "nodejs",
        "express",
        "fastapi",
        "django",
        "flask",
        "spring",
        "spring boot",
        "laravel",
        "dotnet",
        "asp.net",
        "typescript",
        "javascript",
        "html",
        "css",
        "tailwind",
        "backend",
        "frontend",
        "fullstack",
        "rest api",
        "graphql",
        "python",
        "java",
        "php",
        "c#",
    ),
    "mobile": (
        "mobile",
        "android",
        "ios",
        "flutter",
        "react native",
        "kotlin",
        "swift",
        "dart",
        "di dong",
        "ung dung di dong",
    ),
    "iot_embedded": (
        "iot",
        "embedded",
        "arduino",
        "esp32",
        "raspberry",
        "stm32",
        "mqtt",
        "fpga",
        "c++",
        "nhung",
        "he thong nhung",
        "robot",
        "robotics",
    ),
    "cloud_devops": (
        "cloud",
        "aws",
        "azure",
        "gcp",
        "docker",
        "kubernetes",
        "devops",
        "ci/cd",
        "terraform",
        "linux",
        "nginx",
        "microservices",
        "dien toan dam may",
    ),
    "security": (
        "security",
        "cybersecurity",
        "pentest",
        "soc",
        "siem",
        "owasp",
        "cryptography",
        "network security",
        "bao mat",
        "an toan thong tin",
        "an ninh mang",
    ),
    "blockchain": (
        "blockchain",
        "solidity",
        "web3",
        "smart contract",
        "ethereum",
        "chuoi khoi",
    ),
    "erp_business": (
        "erp",
        "crm",
        "ecommerce",
        "thuong mai dien tu",
        "he thong thong tin",
        "quan ly",
        "business analyst",
        "ba",
        "odoo",
        "sap",
    ),
    "qa_testing": (
        "testing",
        "qa",
        "qc",
        "selenium",
        "playwright",
        "cypress",
        "junit",
        "pytest",
        "automation test",
        "kiem thu",
        "kiem thu phan mem",
    ),
}

EXPERIENCE_MARKERS: tuple[str, ...] = (
    "project",
    "du an",
    "experience",
    "kinh nghiem",
    "intern",
    "thuc tap",
    "github",
    "gitlab",
    "certificate",
    "chung chi",
    "portfolio",
)


def classify_gpa_tier(gpa: float | None) -> tuple[str, str]:
    """Phân tầng học lực theo thang điểm 4.0 chính thức của student_profiles."""
    if gpa is None:
        return "UNKNOWN", TIER_LABELS["UNKNOWN"]
    if gpa >= 3.6:
        return "EXCELLENT", TIER_LABELS["EXCELLENT"]
    if gpa >= 3.2:
        return "GOOD", TIER_LABELS["GOOD"]
    if gpa >= 2.5:
        return "FAIR", TIER_LABELS["FAIR"]
    if gpa >= 2.0:
        return "AVERAGE", TIER_LABELS["AVERAGE"]
    return "WEAK", TIER_LABELS["WEAK"]


def normalize_text(value: str | None) -> str:
    """Chuẩn hóa tiếng Việt không dấu, chữ thường để đối chiếu từ khóa ổn định."""
    if not value:
        return ""
    replaced = value.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", replaced)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"\s+", " ", stripped).strip().lower()
    return cleaned


def _contains_keyword(normalized_haystack: str, normalized_kw: str) -> bool:
    if not normalized_haystack or not normalized_kw:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(normalized_kw) + r"(?![a-z0-9])"
    return re.search(pattern, normalized_haystack) is not None


def extract_cv_text(object_key: str | None, mime_type: str | None, size_bytes: int | None) -> tuple[str, str]:
    """Đọc nội dung CV PDF/DOCX an toàn từ object storage; lỗi/ảnh scan trả UNREADABLE."""
    if not object_key or not mime_type:
        return "", "NO_CV"
    if size_bytes is not None and size_bytes > MAX_CV_BYTES:
        return "", "UNREADABLE"
    try:
        content = storage.get(object_key)
    except Exception:
        return "", "UNREADABLE"

    if not content or len(content) > MAX_CV_BYTES:
        return "", "UNREADABLE"

    try:
        if mime_type == "application/pdf":
            reader = PdfReader(io.BytesIO(content))
            chunks: list[str] = []
            total_len = 0
            for page in reader.pages[:MAX_CV_PAGES]:
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    chunks.append(page_text)
                    total_len += len(page_text)
                    if total_len >= MAX_CV_CHARS:
                        break
            extracted = "\n".join(chunks)[:MAX_CV_CHARS].strip()
            return (extracted, "READ") if extracted else ("", "UNREADABLE")

        if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            doc = Document(io.BytesIO(content))
            chunks = []
            total_len = 0
            for p in doc.paragraphs:
                txt = p.text.strip()
                if txt:
                    chunks.append(txt)
                    total_len += len(txt)
                    if total_len >= MAX_CV_CHARS:
                        break
            if total_len < MAX_CV_CHARS:
                for table in doc.tables:
                    for row in table.rows:
                        row_txt = " ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                        if row_txt:
                            chunks.append(row_txt)
                            total_len += len(row_txt)
                            if total_len >= MAX_CV_CHARS:
                                break
                    if total_len >= MAX_CV_CHARS:
                        break
            extracted = "\n".join(chunks)[:MAX_CV_CHARS].strip()
            return (extracted, "READ") if extracted else ("", "UNREADABLE")
    except Exception:
        return "", "UNREADABLE"

    return "", "UNREADABLE"


def analyze_student_profile(
    cv_text: str,
    cv_status: str,
    skills: str | None,
    program_name: str | None,
) -> dict:
    """Trích xuất từ khóa kỹ năng, nhóm chuyên môn và điểm hoàn thiện hồ sơ (0..100)."""
    combined = " ".join(part for part in (cv_text, skills or "", program_name or "") if part)
    norm_combined = normalize_text(combined)
    norm_skills = normalize_text(skills)

    keywords: list[str] = []
    seen_kw: set[str] = set()
    domains: set[str] = set()

    for domain, kw_list in DOMAIN_KEYWORDS.items():
        for kw in kw_list:
            if _contains_keyword(norm_combined, kw):
                domains.add(domain)
                if kw not in seen_kw:
                    seen_kw.add(kw)
                    keywords.append(kw)

    if norm_skills:
        for raw_token in re.split(r"[,;/|\n]+", skills or ""):
            token_norm = normalize_text(raw_token)
            if len(token_norm) >= 2 and token_norm not in seen_kw:
                seen_kw.add(token_norm)
                keywords.append(token_norm)

    profile_score = 0
    if cv_status == "READ":
        profile_score += 35
    elif cv_status == "UNREADABLE":
        profile_score += 10
    profile_score += min(len(keywords), 6) * 5
    if norm_skills:
        profile_score += 15
    if any(_contains_keyword(norm_combined, marker) for marker in EXPERIENCE_MARKERS):
        profile_score += 20

    return {
        "keywords": keywords[:12],
        "domains": sorted(domains),
        "profile_score": min(profile_score, 100),
    }


def compute_expertise_match(
    student_keywords: list[str],
    student_domains: list[str],
    advisor_expertise: str | None,
) -> tuple[int, list[str]]:
    """Chấm điểm tương thích giữa hồ sơ/CV sinh viên và chuyên môn giảng viên."""
    norm_exp = normalize_text(advisor_expertise)
    if not norm_exp:
        return 0, []

    matched_keywords: list[str] = []
    score = 0
    for kw in student_keywords:
        if _contains_keyword(norm_exp, kw):
            matched_keywords.append(kw)
            score += 3

    advisor_domains: set[str] = set()
    for domain, kw_list in DOMAIN_KEYWORDS.items():
        if any(_contains_keyword(norm_exp, kw) for kw in kw_list):
            advisor_domains.add(domain)

    shared_domains = set(student_domains) & advisor_domains
    score += len(shared_domains) * 2
    return score, matched_keywords[:5]


def _empty_tier_counts() -> dict[str, int]:
    return {tier: 0 for tier in TIER_ORDER}


def _require_offering_in_scope(db: Session, principal: Principal, offering_id: UUID) -> dict:
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được phân công tự động")

    scope_cond = "TRUE" if principal.has_role("ADMIN") else faculty_scope("o")
    offering = (
        db.execute(
            text(
                f"""SELECT o.id, o.name, o.faculty_id, o.status, f.name AS faculty_name
                    FROM course_offerings o
                    JOIN faculties f ON f.id = o.faculty_id
                    WHERE o.id = :oid AND {scope_cond}"""
            ),
            {"oid": offering_id, "actor": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not offering:
        raise DomainError(404, "OFFERING_NOT_FOUND", "Không tìm thấy đợt học phần trong phạm vi Khoa")
    if offering["status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(
            409,
            "OFFERING_NOT_ACTIVE",
            "Chỉ phân công GVHD cho đợt học phần đang ở trạng thái OPEN hoặc ACTIVE",
        )
    return dict(offering)


def _load_faculty_advisors(db: Session, faculty_id: UUID, offering_id: UUID) -> list[dict]:
    rows = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.staff_code, sp.title, sp.expertise, sp.max_supervisions,
                          COALESCE(sp.full_name, u.username::text) AS full_name,
                          (SELECT count(*) FROM course_enrollments ce
                           WHERE ce.assigned_advisor_id = sp.user_id
                             AND ce.status = 'ACTIVE'
                             AND ce.offering_id <> :oid)::int AS other_offering_supervisions,
                          (SELECT count(*) FROM course_enrollments ce
                           WHERE ce.assigned_advisor_id = sp.user_id
                             AND ce.status = 'ACTIVE')::int AS total_active_supervisions
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id
                   WHERE u.status = 'ACTIVE'
                     AND sp.faculty_id = :fid
                     AND EXISTS (
                       SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                       WHERE ur.user_id = sp.user_id AND r.code = 'ADVISOR'
                         AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                         AND (ur.valid_to IS NULL OR ur.valid_to > now())
                     )
                   ORDER BY sp.staff_code ASC, full_name ASC"""
            ),
            {"fid": faculty_id, "oid": offering_id},
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]


def _load_offering_enrollments(db: Session, offering_id: UUID) -> list[dict]:
    rows = (
        db.execute(
            text(
                """SELECT ce.id AS enrollment_id, ce.offering_id, ce.student_id,
                          ce.assigned_advisor_id,
                          sp.student_code, sp.full_name AS student_name,
                          sp.gpa, sp.skills,
                          sc.code AS class_code,
                          p.name AS program_name,
                          ta.id AS active_assignment_id,
                          lcv.file_id AS latest_cv_file_id,
                          lcv.original_name AS latest_cv_file_name,
                          lcv.object_key AS latest_cv_object_key,
                          lcv.mime_type AS latest_cv_mime_type,
                          lcv.size_bytes AS latest_cv_size_bytes,
                          lcv.version AS latest_cv_version
                   FROM course_enrollments ce
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN student_classes sc ON sc.id = sp.class_id
                   JOIN programs p ON p.id = sc.program_id
                   LEFT JOIN thesis_assignments ta
                     ON ta.enrollment_id = ce.id AND ta.status = 'ACTIVE'
                   LEFT JOIN LATERAL (
                       SELECT cv.file_id, cv.version, f.original_name, f.object_key, f.mime_type, f.size_bytes
                       FROM student_cvs cv
                       JOIN files f ON f.id = cv.file_id
                       WHERE cv.student_id = ce.student_id AND f.status = 'READY'
                       ORDER BY cv.version DESC
                       LIMIT 1
                   ) lcv ON TRUE
                   WHERE ce.offering_id = :oid AND ce.status = 'ACTIVE'
                   ORDER BY sp.student_code ASC"""
            ),
            {"oid": offering_id},
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]


def _build_advisor_summary(
    adv: dict,
    effective_cap: int,
    excluded: bool,
    fixed_count: int,
    assigned_count: int,
    tier_counts: dict[str, int],
) -> dict:
    return {
        "advisor_id": str(adv["user_id"]),
        "staff_code": adv["staff_code"],
        "full_name": adv["full_name"],
        "title": adv["title"],
        "expertise": adv["expertise"],
        "max_supervisions": resolve_staff_max_supervisions(adv["max_supervisions"]),
        "other_offering_supervisions": adv["other_offering_supervisions"],
        "effective_cap": effective_cap,
        "excluded": excluded,
        "existing_count": fixed_count,
        "assigned_new_count": assigned_count,
        "total_in_offering": fixed_count + assigned_count,
        "tier_counts": dict(tier_counts),
    }


def _format_assignment_reason(
    tier_label: str,
    gpa_val: float | None,
    cv_status: str,
    matched_keywords: list[str],
    tier_count_after: int,
) -> str:
    gpa_part = f"GPA {gpa_val:.2f} ({tier_label})" if gpa_val is not None else f"Học lực: {tier_label}"
    if matched_keywords:
        kw_part = f"khớp chuyên môn ({', '.join(matched_keywords)})"
    elif cv_status == "READ":
        kw_part = "đã đọc CV & hồ sơ, ưu tiên chia đều tầng học lực"
    else:
        kw_part = "chia đều theo tầng học lực"
    return f"{gpa_part}; {kw_part} (GV có {tier_count_after} SV nhóm {tier_label})."


def preview_auto_assign(db: Session, principal: Principal, payload) -> dict:
    offering = _require_offering_in_scope(db, principal, payload.offering_id)
    advisors = _load_faculty_advisors(db, offering["faculty_id"], offering["id"])
    if not advisors:
        raise DomainError(
            409,
            "NO_ACTIVE_ADVISORS",
            f"Khoa {offering['faculty_name']} chưa có giảng viên hướng dẫn đang hoạt động",
        )

    excluded_set = {str(x) for x in payload.excluded_advisor_ids}
    enrollments = _load_offering_enrollments(db, offering["id"])

    adv_by_id = {str(a["user_id"]): a for a in advisors}
    effective_caps: dict[str, int] = {}
    tier_counts_by_adv: dict[str, dict[str, int]] = {}
    fixed_counts: dict[str, int] = {}
    new_counts: dict[str, int] = {}

    for a in advisors:
        aid = str(a["user_id"])
        staff_max = resolve_staff_max_supervisions(a["max_supervisions"])
        remaining_global = max(0, staff_max - int(a["other_offering_supervisions"]))
        effective_caps[aid] = min(int(payload.max_students_per_advisor), remaining_global)
        tier_counts_by_adv[aid] = _empty_tier_counts()
        fixed_counts[aid] = 0
        new_counts[aid] = 0

    fixed_enrollments: list[dict] = []
    target_enrollments: list[dict] = []

    for ce in enrollments:
        gpa_val = float(ce["gpa"]) if ce["gpa"] is not None else None
        tier, tier_label = classify_gpa_tier(gpa_val)
        ce["gpa_float"] = gpa_val
        ce["gpa_tier"] = tier
        ce["gpa_tier_label"] = tier_label

        has_advisor = ce["assigned_advisor_id"] is not None
        has_active_thesis = ce["active_assignment_id"] is not None

        if payload.mode == "UNASSIGNED_ONLY":
            is_fixed = has_advisor
        else:
            is_fixed = has_advisor and has_active_thesis

        if is_fixed:
            fixed_enrollments.append(ce)
            aid = str(ce["assigned_advisor_id"])
            if aid in tier_counts_by_adv:
                tier_counts_by_adv[aid][tier] += 1
                fixed_counts[aid] += 1
        else:
            target_enrollments.append(ce)

    eligible_advisors = [
        a for a in advisors if str(a["user_id"]) not in excluded_set
    ]
    if target_enrollments and not eligible_advisors:
        raise DomainError(
            409,
            "ALL_ADVISORS_EXCLUDED",
            "Không còn giảng viên hướng dẫn nào tham gia sau khi loại trừ",
        )

    # Phân tích CV & hồ sơ cho các SV cần phân công
    analyzed_targets: list[dict] = []
    for ce in target_enrollments:
        cv_text, cv_status = extract_cv_text(
            ce["latest_cv_object_key"],
            ce["latest_cv_mime_type"],
            ce["latest_cv_size_bytes"],
        )
        analysis = analyze_student_profile(cv_text, cv_status, ce["skills"], ce["program_name"])
        analyzed_targets.append(
            {
                **ce,
                "cv_status": cv_status,
                "extracted_keywords": analysis["keywords"],
                "domains": analysis["domains"],
                "profile_score": analysis["profile_score"],
            }
        )

    proposals: list[dict] = []
    unassigned: list[dict] = []
    tier_counts_summary = _empty_tier_counts()

    for tier_idx, tier in enumerate(TIER_ORDER):
        higher_tiers = TIER_ORDER[:tier_idx]
        tier_students = [s for s in analyzed_targets if s["gpa_tier"] == tier]
        tier_students.sort(
            key=lambda s: (
                -(s["gpa_float"] if s["gpa_float"] is not None else -1.0),
                -s["profile_score"],
                s["student_code"] or "",
            )
        )

        for sv in tier_students:
            tier_counts_summary[tier] += 1
            candidates = [
                a
                for a in eligible_advisors
                if (fixed_counts[str(a["user_id"])] + new_counts[str(a["user_id"])])
                < effective_caps[str(a["user_id"])]
            ]
            if not candidates:
                unassigned.append(
                    {
                        "enrollment_id": str(sv["enrollment_id"]),
                        "student_id": str(sv["student_id"]),
                        "student_code": sv["student_code"],
                        "student_name": sv["student_name"],
                        "class_code": sv["class_code"],
                        "gpa": sv["gpa_float"],
                        "gpa_tier": sv["gpa_tier"],
                        "gpa_tier_label": sv["gpa_tier_label"],
                        "cv_status": sv["cv_status"],
                        "reason": "Đã hết chỉ tiêu hướng dẫn của các giảng viên tham gia trong đợt",
                    }
                )
                continue

            best_adv = None
            best_key = None
            best_match_score = 0
            best_matched_kw: list[str] = []

            for adv in candidates:
                aid = str(adv["user_id"])
                match_score, matched_kw = compute_expertise_match(
                    sv["extracted_keywords"],
                    sv["domains"],
                    adv["expertise"],
                )
                higher_total = sum(tier_counts_by_adv[aid][ht] for ht in higher_tiers)
                total_in_off = fixed_counts[aid] + new_counts[aid]
                sort_key = (
                    tier_counts_by_adv[aid][tier],
                    higher_total,
                    total_in_off,
                    -match_score,
                    adv["staff_code"] or "",
                )
                if best_key is None or sort_key < best_key:
                    best_key = sort_key
                    best_adv = adv
                    best_match_score = match_score
                    best_matched_kw = matched_kw

            assert best_adv is not None
            chosen_aid = str(best_adv["user_id"])
            tier_counts_by_adv[chosen_aid][tier] += 1
            new_counts[chosen_aid] += 1

            proposals.append(
                {
                    "enrollment_id": str(sv["enrollment_id"]),
                    "student_id": str(sv["student_id"]),
                    "student_code": sv["student_code"],
                    "student_name": sv["student_name"],
                    "class_code": sv["class_code"],
                    "program_name": sv["program_name"],
                    "gpa": sv["gpa_float"],
                    "gpa_tier": sv["gpa_tier"],
                    "gpa_tier_label": sv["gpa_tier_label"],
                    "skills": sv["skills"],
                    "has_cv": sv["latest_cv_file_id"] is not None,
                    "cv_file_id": str(sv["latest_cv_file_id"]) if sv["latest_cv_file_id"] else None,
                    "cv_file_name": sv["latest_cv_file_name"],
                    "cv_status": sv["cv_status"],
                    "extracted_keywords": sv["extracted_keywords"],
                    "profile_score": sv["profile_score"],
                    "previous_advisor_id": (
                        str(sv["assigned_advisor_id"]) if sv["assigned_advisor_id"] else None
                    ),
                    "advisor_id": chosen_aid,
                    "advisor_code": best_adv["staff_code"],
                    "advisor_name": best_adv["full_name"],
                    "advisor_title": best_adv["title"],
                    "match_score": best_match_score,
                    "matched_keywords": best_matched_kw,
                    "reason": _format_assignment_reason(
                        sv["gpa_tier_label"],
                        sv["gpa_float"],
                        sv["cv_status"],
                        best_matched_kw,
                        tier_counts_by_adv[chosen_aid][tier],
                    ),
                }
            )

    advisor_summaries = [
        _build_advisor_summary(
            adv_by_id[str(a["user_id"])],
            effective_caps[str(a["user_id"])],
            str(a["user_id"]) in excluded_set,
            fixed_counts[str(a["user_id"])],
            new_counts[str(a["user_id"])],
            tier_counts_by_adv[str(a["user_id"])],
        )
        for a in advisors
    ]

    return {
        "offering_id": str(offering["id"]),
        "offering_name": offering["name"],
        "faculty_id": str(offering["faculty_id"]),
        "faculty_name": offering["faculty_name"],
        "max_students_per_advisor": payload.max_students_per_advisor,
        "mode": payload.mode,
        "excluded_advisor_ids": [str(x) for x in payload.excluded_advisor_ids],
        "summary": {
            "total_active_enrollments": len(enrollments),
            "fixed_count": len(fixed_enrollments),
            "target_count": len(target_enrollments),
            "assigned_count": len(proposals),
            "unassigned_count": len(unassigned),
            "tier_distribution": tier_counts_summary,
        },
        "advisor_summaries": advisor_summaries,
        "proposals": proposals,
        "unassigned": unassigned,
    }


def commit_auto_assign(db: Session, principal: Principal, payload) -> dict:
    lock_actor(db, principal)
    offering = _require_offering_in_scope(db, principal, payload.offering_id)
    advisors = _load_faculty_advisors(db, offering["faculty_id"], offering["id"])
    adv_by_id = {str(a["user_id"]): a for a in advisors}
    excluded_set = {str(x) for x in payload.excluded_advisor_ids}

    enrollments = _load_offering_enrollments(db, offering["id"])
    ce_by_id = {str(ce["enrollment_id"]): ce for ce in enrollments}

    seen_eids: set[str] = set()
    planned_by_eid: dict[str, str] = {}
    for item in payload.assignments:
        eid_str = str(item.enrollment_id)
        aid_str = str(item.advisor_id)
        if eid_str in seen_eids:
            raise DomainError(422, "DUPLICATE_ENROLLMENT", "Danh sách xác nhận có sinh viên bị trùng lặp")
        seen_eids.add(eid_str)

        ce = ce_by_id.get(eid_str)
        if not ce:
            raise DomainError(
                404,
                "ENROLLMENT_NOT_FOUND",
                "Sinh viên ghi danh không tồn tại hoặc không thuộc đợt học phần đã chọn",
            )
        if ce["active_assignment_id"] is not None and str(ce["assigned_advisor_id"] or "") != aid_str:
            raise DomainError(
                409,
                "ACTIVE_THESIS_LOCKED",
                f"Sinh viên {ce['student_name']} ({ce['student_code']}) đã có đề tài ĐATN được duyệt, không thể đổi tự động",
            )

        adv = adv_by_id.get(aid_str)
        if not adv:
            raise DomainError(
                409,
                "ADVISOR_INVALID",
                "Giảng viên hướng dẫn không hợp lệ hoặc không thuộc khoa của đợt học phần",
            )
        if aid_str in excluded_set and str(ce["assigned_advisor_id"] or "") != aid_str:
            raise DomainError(
                409,
                "ADVISOR_EXCLUDED",
                f"Giảng viên {adv['full_name']} đang nằm trong danh sách loại trừ của đợt",
            )
        planned_by_eid[eid_str] = aid_str

    # Tính tải cuối cùng theo từng GVHD sau commit
    final_in_offering: dict[str, int] = {aid: 0 for aid in adv_by_id}
    final_tier_counts: dict[str, dict[str, int]] = {aid: _empty_tier_counts() for aid in adv_by_id}

    for eid_str, ce in ce_by_id.items():
        final_aid = planned_by_eid.get(
            eid_str,
            str(ce["assigned_advisor_id"]) if ce["assigned_advisor_id"] else None,
        )
        if final_aid and final_aid in final_in_offering:
            final_in_offering[final_aid] += 1
            gpa_val = float(ce["gpa"]) if ce["gpa"] is not None else None
            tier, _ = classify_gpa_tier(gpa_val)
            final_tier_counts[final_aid][tier] += 1

    # Kiểm tra trần của đợt và trần max_supervisions riêng của giảng viên (Phương án 1)
    for aid_str in set(planned_by_eid.values()):
        adv = adv_by_id[aid_str]
        in_off = final_in_offering[aid_str]
        if in_off > payload.max_students_per_advisor:
            raise DomainError(
                409,
                "ADVISOR_OFFERING_CAP_EXCEEDED",
                f"GVHD {adv['full_name']} vượt quá trần {payload.max_students_per_advisor} SV của đợt ({in_off} SV)",
            )
        staff_max = resolve_staff_max_supervisions(adv["max_supervisions"])
        total_active = in_off + int(adv["other_offering_supervisions"])
        if total_active > staff_max:
            raise DomainError(
                409,
                "ADVISOR_QUOTA_EXCEEDED",
                f"GVHD {adv['full_name']} vượt quá hạn mức tối đa {staff_max} SV toàn hệ thống",
            )

    old_adv_lookup: dict[str, dict] = {
        str(k): {"full_name": v["full_name"], "staff_code": v["staff_code"]}
        for k, v in adv_by_id.items()
    }
    missing_old_ids = {
        ce["assigned_advisor_id"]
        for eid_str in planned_by_eid
        if (ce := ce_by_id.get(eid_str))
        and ce["assigned_advisor_id"]
        and str(ce["assigned_advisor_id"]) not in old_adv_lookup
    }
    if missing_old_ids:
        extra_rows = (
            db.execute(
                text(
                    """SELECT sp.user_id, sp.staff_code, COALESCE(sp.full_name, u.username::text) AS full_name
                       FROM staff_profiles sp JOIN users u ON u.id = sp.user_id
                       WHERE sp.user_id = ANY(:ids)"""
                ),
                {"ids": list(missing_old_ids)},
            )
            .mappings()
            .all()
        )
        for er in extra_rows:
            old_adv_lookup[str(er["user_id"])] = {
                "full_name": er["full_name"],
                "staff_code": er["staff_code"],
            }

    updated_count = 0
    advisor_added_students: dict[str, list[dict]] = {}
    advisor_removed_students: dict[str, list[dict]] = {}

    for eid_str, aid_str in planned_by_eid.items():
        ce = ce_by_id[eid_str]
        old_aid_str = str(ce["assigned_advisor_id"]) if ce["assigned_advisor_id"] else None
        if old_aid_str == aid_str:
            continue

        adv = adv_by_id[aid_str]
        old_adv_info = old_adv_lookup.get(old_aid_str, {}) if old_aid_str else {}
        eid_uuid = UUID(eid_str)
        aid_uuid = UUID(aid_str)

        db.execute(
            text("UPDATE course_enrollments SET assigned_advisor_id = :aid, updated_at = now() WHERE id = :eid"),
            {"aid": aid_uuid, "eid": eid_uuid},
        )
        db.execute(
            text(
                """UPDATE topic_proposals SET advisor_id = :aid, updated_at = now()
                   WHERE enrollment_id = :eid AND status NOT IN ('FACULTY_APPROVED', 'APPROVED', 'REJECTED', 'WITHDRAWN')"""
            ),
            {"aid": aid_uuid, "eid": eid_uuid},
        )
        audit_action = (
            "ENROLLMENT_ADVISOR_REASSIGNED" if old_aid_str else "ENROLLMENT_ADVISOR_ASSIGNED"
        )
        db.execute(
            text(
                """INSERT INTO audit_logs(actor_id, entity, entity_id, action, before_json, after_json, created_at)
                   VALUES (:actor, 'course_enrollments', :eid, :action,
                           CAST(:before AS jsonb), CAST(:after AS jsonb), clock_timestamp())"""
            ),
            {
                "actor": principal.user_id,
                "eid": eid_uuid,
                "action": audit_action,
                "before": json.dumps(
                    {
                        "assigned_advisor_id": old_aid_str,
                        "advisor_name": old_adv_info.get("full_name"),
                        "advisor_staff_code": old_adv_info.get("staff_code"),
                    }
                ),
                "after": json.dumps(
                    {
                        "assigned_advisor_id": aid_str,
                        "advisor_name": adv["full_name"],
                        "advisor_staff_code": adv["staff_code"],
                        "reason": payload.reason,
                        "source": "AUTO_ASSIGN",
                    }
                ),
            },
        )
        if old_aid_str:
            old_name = old_adv_info.get("full_name") or "GVHD trước"
            db.execute(
                text(
                    """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                       VALUES (:uid, 'ENROLLMENT_ADVISOR_REASSIGNED', :subject, CAST(:payload AS jsonb))"""
                ),
                {
                    "uid": ce["student_id"],
                    "subject": f"Khoa đã đổi Giảng viên hướng dẫn từ {old_name} sang {adv['full_name']}. Lý do: {payload.reason}",
                    "payload": json.dumps(
                        {
                            "enrollment_id": eid_str,
                            "offering_id": str(offering["id"]),
                            "previous_advisor_id": old_aid_str,
                            "advisor_id": aid_str,
                            "reason": payload.reason,
                        }
                    ),
                },
            )
            advisor_removed_students.setdefault(old_aid_str, []).append(
                {
                    "student_code": ce["student_code"],
                    "student_name": ce["student_name"],
                    "new_advisor_name": adv["full_name"],
                }
            )
        else:
            db.execute(
                text(
                    """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                       VALUES (:uid, 'ENROLLMENT_ADVISOR_ASSIGNED', :subject, CAST(:payload AS jsonb))"""
                ),
                {
                    "uid": ce["student_id"],
                    "subject": f"Khoa đã phân công Giảng viên hướng dẫn: {adv['full_name']}",
                    "payload": json.dumps(
                        {
                            "enrollment_id": eid_str,
                            "offering_id": str(offering["id"]),
                            "advisor_id": aid_str,
                        }
                    ),
                },
            )
        advisor_added_students.setdefault(aid_str, []).append(
            {"student_code": ce["student_code"], "student_name": ce["student_name"]}
        )
        updated_count += 1

    for old_aid_str, removed_students in advisor_removed_students.items():
        preview_names = ", ".join(
            f"{s['student_name']} ({s['student_code']})" for s in removed_students[:3]
        )
        if len(removed_students) > 3:
            preview_names += f" và {len(removed_students) - 3} SV khác"
        db.execute(
            text(
                """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                   VALUES (:uid, 'ADVISOR_UNASSIGNED', :subject, CAST(:payload AS jsonb))"""
            ),
            {
                "uid": UUID(old_aid_str),
                "subject": f"Khoa đã điều chuyển {len(removed_students)} sinh viên ({offering['name']}) sang GVHD khác: {preview_names}. Lý do: {payload.reason}",
                "payload": json.dumps(
                    {
                        "offering_id": str(offering["id"]),
                        "removed_count": len(removed_students),
                        "reason": payload.reason,
                    }
                ),
            },
        )

    for aid_str, students in advisor_added_students.items():
        preview_names = ", ".join(f"{s['student_name']} ({s['student_code']})" for s in students[:3])
        if len(students) > 3:
            preview_names += f" và {len(students) - 3} SV khác"
        db.execute(
            text(
                """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                   VALUES (:uid, 'ADVISOR_ASSIGNED', :subject, CAST(:payload AS jsonb))"""
            ),
            {
                "uid": UUID(aid_str),
                "subject": f"Bạn được Khoa phân công hướng dẫn {len(students)} sinh viên mới ({offering['name']}): {preview_names}",
                "payload": json.dumps(
                    {
                        "offering_id": str(offering["id"]),
                        "assigned_count": len(students),
                    }
                ),
            },
        )

    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id, entity, entity_id, action, after_json)
               VALUES (:actor, 'course_offerings', :oid, 'AUTO_ASSIGN_ADVISORS', CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "oid": offering["id"],
            "after": json.dumps(
                {
                    "mode": payload.mode,
                    "max_students_per_advisor": payload.max_students_per_advisor,
                    "excluded_advisor_ids": [str(x) for x in payload.excluded_advisor_ids],
                    "submitted_count": len(planned_by_eid),
                    "updated_count": updated_count,
                    "reason": payload.reason,
                }
            ),
        },
    )

    advisor_summaries = [
        _build_advisor_summary(
            a,
            min(
                int(payload.max_students_per_advisor),
                max(
                    0,
                    resolve_staff_max_supervisions(a["max_supervisions"])
                    - int(a["other_offering_supervisions"]),
                ),
            ),
            str(a["user_id"]) in excluded_set,
            final_in_offering[str(a["user_id"])],
            0,
            final_tier_counts[str(a["user_id"])],
        )
        for a in advisors
    ]

    db.commit()
    return {
        "offering_id": str(offering["id"]),
        "offering_name": offering["name"],
        "updated_count": updated_count,
        "advisor_summaries": advisor_summaries,
    }
