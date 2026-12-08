"""Tổng hợp điểm đạt chuẩn đầu ra CLO và ánh xạ PLO cho học phần tích hợp ĐH Vinh."""

from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

CLO_PLO_CATALOG: dict[str, dict[str, str]] = {
    "CLO1.1": {"plo": "PLO1", "label": "Tuân thủ nội quy, an toàn & quy trình làm việc tại cơ sở"},
    "CLO1.2": {"plo": "PLO1", "label": "Ý thức kỷ luật, đạo đức nghề nghiệp và trách nhiệm"},
    "CLO2.1": {"plo": "PLO2", "label": "Vận dụng kiến thức nền tảng phân tích bài toán thực tiễn"},
    "CLO2.2": {"plo": "PLO3", "label": "Độ sâu chuyên môn và thiết kế giải pháp công nghệ"},
    "CLO2.3": {"plo": "PLO8", "label": "Thái độ học tập chủ động, tự nghiên cứu giải pháp mới"},
    "CLO2.4": {"plo": "PLO7", "label": "Kỹ năng lập kế hoạch, quản lý thời gian và tiến độ"},
    "CLO2.5": {"plo": "PLO4", "label": "Chất lượng cài đặt, kiểm thử và hoàn thiện sản phẩm phần mềm"},
    "CLO3.2": {"plo": "PLO5", "label": "Kỹ năng thuyết trình, giao tiếp và bảo vệ luận điểm kỹ thuật"},
    "CLO3.3": {"plo": "PLO5", "label": "Phân tích, phản biện và trả lời câu hỏi chuyên môn"},
    "CLO3.4": {"plo": "PLO6", "label": "Kỹ năng phối hợp làm việc nhóm và trao đổi với GVHD/cơ sở"},
    "CLO4.2": {"plo": "PLO7", "label": "Cấu trúc, trình bày văn phong khoa học báo cáo ĐATN"},
    "CLO4.3": {"plo": "PLO7", "label": "Sử dụng thuật ngữ chuyên ngành và trích dẫn chuẩn xác"},
    "CLO4.4": {"plo": "PLO7", "label": "Tính logic, biểu đồ hóa và minh họa kiến trúc hệ thống"},
    "CLO4.5": {"plo": "PLO7", "label": "Thể thức văn bản, tài liệu đặc tả và hướng dẫn sử dụng"},
    "CLO4.6": {"plo": "PLO4", "label": "Tính hoàn chỉnh và giá trị thực tiễn của sản phẩm ĐATN"},
    "CLO4.7": {"plo": "PLO5", "label": "Tác phong trình bày và trả lời hội đồng bảo vệ"},
    "CLO4.8": {"plo": "PLO8", "label": "Định hướng phát triển, cải tiến và học tập suốt đời"},
}


def _normalize_clo_code(raw_code: str | None) -> str | None:
    if not raw_code:
        return None
    code = str(raw_code).strip().upper()
    if code.startswith("CLO"):
        return code
    if code.startswith("NV"):
        return "CLO2.1"
    if code.startswith("ETH"):
        return "CLO1.2"
    return None


def compute_enrollment_clo_scores(db: Session, enrollment_id: UUID) -> dict:
    """Tổng hợp chi tiết tỷ lệ đạt theo từng CLO và PLO từ 4 nguồn rubric A1.1, A1.2, A2.1, A2.2."""
    buckets: dict[str, dict] = {}

    def _accumulate(items: list | None, source_tag: str):
        if not isinstance(items, list):
            return
        for it in items:
            if not isinstance(it, dict):
                continue
            clo = _normalize_clo_code(it.get("criterion_code"))
            if not clo:
                continue
            max_sc = Decimal(str(it.get("max_score") if it.get("max_score") is not None else 1))
            if max_sc <= 0:
                continue
            if it.get("score") is not None:
                sc = Decimal(str(it["score"]))
            elif it.get("achieved") is not None:
                sc = max_sc if it.get("achieved") else Decimal("0")
            else:
                continue

            entry = buckets.setdefault(
                clo,
                {
                    "clo": clo,
                    "plo": CLO_PLO_CATALOG.get(clo, {}).get("plo", "PLO_OTHER"),
                    "label": CLO_PLO_CATALOG.get(clo, {}).get("label", clo),
                    "score": Decimal("0"),
                    "max_score": Decimal("0"),
                    "sources": set(),
                },
            )
            entry["score"] += sc
            entry["max_score"] += max_sc
            entry["sources"].add(source_tag)

    # 1. A1.1 Company evaluation rubric_json
    ce_rubric = db.scalar(
        text(
            """SELECT ce.rubric_json
            FROM company_evaluations ce
            JOIN internship_placements ip ON ip.id = ce.placement_id
            WHERE ip.enrollment_id = :eid AND ce.status IN ('VERIFIED','SUBMITTED')
            ORDER BY (ce.status = 'VERIFIED') DESC, ce.updated_at DESC
            LIMIT 1"""
        ),
        {"eid": enrollment_id},
    )
    if isinstance(ce_rubric, dict):
        _accumulate(ce_rubric.get("items"), "A1.1")

    # 2. A1.2 Advisor evaluation rubric_json
    adv_rubric = db.scalar(
        text(
            """SELECT ae.rubric_json
            FROM advisor_evaluations ae
            JOIN thesis_assignments ta ON ta.id = ae.assignment_id
            WHERE ta.enrollment_id = :eid AND ta.status <> 'CANCELLED'
              AND ae.status IN ('SUBMITTED','APPROVED','CONFIRMED')
            ORDER BY ae.submitted_at DESC NULLS LAST, ae.created_at DESC
            LIMIT 1"""
        ),
        {"eid": enrollment_id},
    )
    if isinstance(adv_rubric, dict):
        _accumulate(adv_rubric.get("items"), "A1.2")

    # 3. A2.1 Reviewer evaluation rubric_json
    rev_rubric = db.scalar(
        text(
            """SELECT re.rubric_json
            FROM reviewer_evaluations re
            JOIN reviewer_assignments ra ON ra.id = re.reviewer_assignment_id
            JOIN thesis_assignments ta ON ta.id = ra.assignment_id
            WHERE ta.enrollment_id = :eid AND ta.status <> 'CANCELLED'
              AND ra.status = 'COMPLETED'
            ORDER BY re.submitted_at DESC NULLS LAST, re.created_at DESC
            LIMIT 1"""
        ),
        {"eid": enrollment_id},
    )
    if isinstance(rev_rubric, dict):
        _accumulate(rev_rubric.get("items"), "A2.1")

    # 4. A2.2 Council score items on latest COMPLETED defense schedule
    council_rows = db.execute(
        text(
            """SELECT csi.criterion_code, csi.raw_score, csi.weight
            FROM council_score_items csi
            JOIN council_scores cs ON cs.id = csi.council_score_id
            WHERE cs.status = 'CONFIRMED'
              AND cs.schedule_id = (
                  SELECT ds.id FROM defense_schedules ds
                  JOIN thesis_assignments ta ON ta.id = ds.assignment_id
                  WHERE ta.enrollment_id = :eid AND ta.status <> 'CANCELLED'
                    AND ds.status = 'COMPLETED'
                  ORDER BY ds.attempt_no DESC, ds.created_at DESC
                  LIMIT 1
              )"""
        ),
        {"eid": enrollment_id},
    ).mappings()
    for c_row in council_rows:
        w = Decimal(str(c_row["weight"] or 0))
        max_sc = (w * Decimal("10")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        raw_sc = Decimal(str(c_row["raw_score"] or 0))
        _accumulate(
            [{"criterion_code": c_row["criterion_code"], "score": raw_sc, "max_score": max_sc}],
            "A2.2",
        )

    clos_out: dict[str, dict] = {}
    plo_agg: dict[str, dict] = {}
    for clo in sorted(buckets.keys()):
        b = buckets[clo]
        pct = (
            (b["score"] / b["max_score"] * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if b["max_score"] > 0
            else Decimal("0.00")
        )
        clos_out[clo] = {
            "plo": b["plo"],
            "label": b["label"],
            "score": float(b["score"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "max_score": float(b["max_score"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "attainment_pct": float(pct),
            "achieved": pct >= Decimal("50.00"),
            "sources": sorted(b["sources"]),
        }
        p_entry = plo_agg.setdefault(
            b["plo"], {"score": Decimal("0"), "max_score": Decimal("0"), "clo_count": 0}
        )
        p_entry["score"] += b["score"]
        p_entry["max_score"] += b["max_score"]
        p_entry["clo_count"] += 1

    plo_summary = {}
    for plo, pe in sorted(plo_agg.items()):
        p_pct = (
            (pe["score"] / pe["max_score"] * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if pe["max_score"] > 0
            else Decimal("0.00")
        )
        plo_summary[plo] = {
            "attainment_pct": float(p_pct),
            "achieved": p_pct >= Decimal("50.00"),
            "clo_count": pe["clo_count"],
        }

    overall_pct = (
        round(sum(v["attainment_pct"] for v in clos_out.values()) / len(clos_out), 2)
        if clos_out
        else 0.0
    )
    return {
        "clos": clos_out,
        "plo_summary": plo_summary,
        "overall_attainment_pct": overall_pct,
    }
