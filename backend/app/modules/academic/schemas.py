from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, EmailStr, Field, field_validator, model_validator

from app.modules.auth.schemas import Input


class FacultyCreate(Input):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)


class ProgramCreate(Input):
    faculty_id: UUID
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)


class ClassCreate(Input):
    program_id: UUID
    code: str = Field(min_length=1, max_length=50)
    cohort: str = Field(min_length=1, max_length=30)


class TermCreate(Input):
    academic_year: str = Field(min_length=1, max_length=12)
    semester: int = Field(ge=1, le=3)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def dates(self):
        if self.end_date < self.start_date:
            raise ValueError("Ngày kết thúc phải sau ngày bắt đầu")
        return self


class CatalogDecision(Input):
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=5, max_length=2000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value):
        return value.strip() if isinstance(value, str) else value


class FacultyEdit(FacultyCreate, CatalogDecision):
    pass


class ProgramEdit(FacultyCreate, CatalogDecision):
    pass  # Parent faculty is immutable here; transfer requires a separate decision flow.


class StudentNameEdit(CatalogDecision):
    full_name: str = Field(min_length=1, max_length=200)
    gpa: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("4"), decimal_places=2
    )

    @field_validator("full_name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class ClassEdit(CatalogDecision):
    code: str = Field(min_length=1, max_length=50)
    cohort: str = Field(min_length=1, max_length=30)


class TermEdit(TermCreate, CatalogDecision):
    pass


class OfferingCreate(Input):
    term_id: UUID
    faculty_id: UUID
    name: str = Field(min_length=1, max_length=180)
    start_at: AwareDatetime
    end_at: AwareDatetime
    enrollment_deadline: AwareDatetime
    internship_submission_deadline: AwareDatetime | None = None
    thesis_submission_deadline: AwareDatetime | None = None
    reviewer_required: bool = True
    offer_reservation_hours: int = Field(default=72, ge=1)

    @model_validator(mode="after")
    def dates(self):
        if self.end_at <= self.start_at or self.enrollment_deadline > self.end_at:
            raise ValueError("Mốc thời gian đợt học phần không hợp lệ")
        for deadline in [self.internship_submission_deadline, self.thesis_submission_deadline]:
            if deadline and not self.start_at <= deadline <= self.end_at:
                raise ValueError("Hạn nộp phải trong thời gian đợt")
        return self


class OfferingTransition(Input):
    expected_status: Literal["DRAFT", "OPEN", "ACTIVE", "CLOSED"]
    status: Literal["OPEN", "ACTIVE", "CLOSED", "ARCHIVED"]
    reason: str = Field(min_length=5, max_length=2000)


class OfferingUpdate(Input):
    name: str = Field(min_length=1, max_length=180)
    start_at: AwareDatetime
    end_at: AwareDatetime
    enrollment_deadline: AwareDatetime
    internship_submission_deadline: AwareDatetime | None = None
    thesis_submission_deadline: AwareDatetime | None = None
    reviewer_required: bool = True
    offer_reservation_hours: int = Field(default=72, ge=1)
    reason: str = Field(min_length=5, max_length=2000)

    @field_validator("name", "reason", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def dates(self):
        if self.end_at <= self.start_at or self.enrollment_deadline > self.end_at:
            raise ValueError("Mốc thời gian đợt học phần không hợp lệ")
        for deadline in [self.internship_submission_deadline, self.thesis_submission_deadline]:
            if deadline and not self.start_at <= deadline <= self.end_at:
                raise ValueError("Hạn nộp phải trong thời gian đợt")
        return self


class PolicyConfig(Input):
    min_pass_tt: float = Field(default=5, ge=0, le=10, allow_inf_nan=False)
    min_pass_datn: float = Field(default=5, ge=0, le=10, allow_inf_nan=False)
    min_pass_council: float = Field(default=5, ge=0, le=10, allow_inf_nan=False)
    min_pass_final: float = Field(default=5, ge=0, le=10, allow_inf_nan=False)
    round_mode: Literal["ROUND_HALF_UP"] = "ROUND_HALF_UP"
    digits: Literal[1] = 1  # final_display_score NUMERIC(3,1) in authoritative SQL
    required_panel_members: int = Field(default=3, ge=1, le=20)
    max_redefenses_in_offering: int = Field(default=1, ge=0, le=20)
    max_weekly_revisions: int = Field(default=3, ge=0, le=100)
    revision_days: int = Field(default=7, ge=1, le=365)
    appeal_window_days: int | None = Field(default=None, ge=1, le=365)
    formula_mode: Literal["FOUR_COMPONENT", "LEGACY_TWO_STAGE"] = "LEGACY_TWO_STAGE"


class PolicyCreate(Input):
    offering_id: UUID
    credits_tt: int = Field(default=4, ge=1)
    credits_datn: int = Field(default=8, ge=1)
    weight_tt: Decimal = Field(default=Decimal("0.4"), ge=0, le=1, decimal_places=4)
    weight_datn: Decimal = Field(default=Decimal("0.6"), ge=0, le=1, decimal_places=4)
    advisor_weight: Decimal = Field(default=Decimal("0.4"), ge=0, le=1, decimal_places=4)
    council_weight: Decimal = Field(default=Decimal("0.6"), ge=0, le=1, decimal_places=4)
    weight_advisor: Decimal | None = Field(default=None, ge=0, le=1, decimal_places=4)
    weight_reviewer: Decimal | None = Field(default=None, ge=0, le=1, decimal_places=4)
    weight_council: Decimal | None = Field(default=None, ge=0, le=1, decimal_places=4)
    policy_json: PolicyConfig = Field(default_factory=PolicyConfig)
    activate: bool = False

    @model_validator(mode="after")
    def weights(self):
        has_four_weights = any(
            w is not None for w in (self.weight_advisor, self.weight_reviewer, self.weight_council)
        )
        if has_four_weights or self.policy_json.formula_mode == "FOUR_COMPONENT":
            if not has_four_weights:
                self.weight_tt = Decimal("0.3000")
                self.weight_advisor = Decimal("0.2000")
                self.weight_reviewer = Decimal("0.1000")
                self.weight_council = Decimal("0.4000")
            elif any(
                w is None
                for w in (self.weight_advisor, self.weight_reviewer, self.weight_council)
            ):
                raise ValueError(
                    "Cần cung cấp đủ trọng số GVHD, GVPB và Hội đồng cho chế độ 4 thành phần"
                )
            total_four = (
                self.weight_tt
                + self.weight_advisor
                + self.weight_reviewer
                + self.weight_council
            )
            if total_four != Decimal("1"):
                raise ValueError("Tổng trọng số 4 thành phần (TT + GVHD + GVPB + HĐ) phải đúng 1.0000")
            self.weight_datn = (Decimal("1") - self.weight_tt).quantize(Decimal("0.0001"))
            if self.weight_datn > 0:
                self.advisor_weight = (self.weight_advisor / self.weight_datn).quantize(
                    Decimal("0.0001")
                )
                self.council_weight = (Decimal("1") - self.advisor_weight).quantize(
                    Decimal("0.0001")
                )
            else:
                self.advisor_weight = Decimal("0.4000")
                self.council_weight = Decimal("0.6000")
            self.policy_json.formula_mode = "FOUR_COMPONENT"
            return self

        if self.weight_tt + self.weight_datn != Decimal(
            "1"
        ) or self.advisor_weight + self.council_weight != Decimal("1"):
            raise ValueError("Tổng trọng số mỗi nhóm phải đúng 1.0000")
        return self


class EligibilityRow(Input):
    student_code: str = Field(min_length=1, max_length=30)
    status: Literal["PENDING", "APPROVED", "REJECTED"] = "PENDING"
    reason: str = Field(min_length=5, max_length=2000)


class EnrollmentRow(Input):
    student_code: str = Field(min_length=1, max_length=30)
    # Display fields from the original frontend must match the official profile if supplied.
    full_name: str | None = Field(default=None, max_length=200)
    class_code: str | None = Field(default=None, max_length=50)


class ImportEligibility(Input):
    offering_id: UUID
    mode: Literal["PREVIEW", "COMMIT"] = "PREVIEW"
    rows: list[EligibilityRow] = Field(min_length=1, max_length=500)
    preview_token: str | None = Field(default=None, max_length=3000)


class ImportEnrollments(Input):
    offering_id: UUID
    mode: Literal["PREVIEW", "COMMIT"] = "PREVIEW"
    rows: list[EnrollmentRow] = Field(min_length=1, max_length=500)
    preview_token: str | None = Field(default=None, max_length=3000)


class EligibilityReview(Input):
    expected_status: Literal["PENDING", "APPROVED", "REJECTED", "OVERRIDDEN"]
    status: Literal["APPROVED", "REJECTED", "OVERRIDDEN"]
    reason: str = Field(min_length=5, max_length=2000)


EligibilityStatus = Literal["PENDING", "APPROVED", "REJECTED", "OVERRIDDEN"]
EligibilitySort = Literal[
    "student_code",
    "-student_code",
    "student_name",
    "-student_name",
    "status",
    "-status",
    "updated_at",
    "-updated_at",
]


class StudentCreate(Input):
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    student_code: str = Field(min_length=1, max_length=30)
    full_name: str = Field(min_length=1, max_length=200)
    class_id: UUID
    gpa: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("4"), decimal_places=2
    )
    reason: str = Field(min_length=5, max_length=2000)


class StaffCreate(Input):
    user_id: UUID
    staff_code: str = Field(min_length=1, max_length=30)
    full_name: str = Field(min_length=1, max_length=200)
    faculty_id: UUID
    title: str | None = Field(default=None, max_length=100)
    expertise: str | None = Field(default=None, max_length=5000)
    max_supervisions: int | None = Field(default=None, ge=0, le=2147483647)
    reason: str = Field(min_length=5, max_length=2000)

    @field_validator("staff_code", "full_name", "reason", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class StaffEdit(CatalogDecision):
    full_name: str = Field(min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=100)
    expertise: str | None = Field(default=None, max_length=5000)
    max_supervisions: int | None = Field(default=None, ge=0, le=2147483647)

    @field_validator("full_name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class StudentAccountRow(Input):
    # Keep malformed cells for per-line preview errors, instead of losing the entire preview.
    student_code: str = Field(max_length=30)
    full_name: str = Field(max_length=200)
    email: str = Field(max_length=250)
    username: str = Field(max_length=100)
    gpa: str = Field(default="", max_length=20)

    @field_validator("gpa", mode="before")
    @classmethod
    def normalize_gpa_input(cls, value):
        if value is None:
            return ""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        return value


class StudentAccountsImport(Input):
    class_id: UUID
    source_verified: Literal[True]
    reason: str = Field(min_length=5, max_length=2000)
    mode: Literal["PREVIEW", "COMMIT"] = "PREVIEW"
    rows: list[StudentAccountRow] = Field(min_length=1, max_length=500)
    preview_token: str | None = Field(default=None, max_length=3000)


class UnifiedStudentRow(Input):
    student_code: str = Field(max_length=30)
    full_name: str = Field(max_length=200)
    email: str = Field(max_length=250)
    username: str = Field(max_length=100)
    class_code: str = Field(max_length=50)
    eligible_status: str = Field(max_length=20)
    reason: str = Field(max_length=2000)
    gpa: str = Field(default="", max_length=20)

    @field_validator("gpa", mode="before")
    @classmethod
    def normalize_gpa_input(cls, value):
        if value is None:
            return ""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        return value


class UnifiedStudentImport(Input):
    offering_id: UUID
    source_verified: Literal[True]
    mode: Literal["PREVIEW", "COMMIT"] = "PREVIEW"
    rows: list[UnifiedStudentRow] = Field(min_length=1, max_length=500)
    preview_token: str | None = Field(default=None, max_length=3000)
