from datetime import date
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import ConfigDict, EmailStr, Field, HttpUrl, model_validator

from app.modules.auth.schemas import Input
from app.modules.theses.schemas import RubricItemInput


class Evidence(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    evidence_type: Literal["PHOTO", "PRODUCT", "CERTIFICATE", "DOCUMENT_LINK"]
    file_id: UUID | None = None
    url: HttpUrl | None = None
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def target(self):
        if (self.file_id is None) == (self.url is None):
            raise ValueError("Minh chứng phải có đúng một file_id hoặc URL http/https")
        return self


class FinalSubmission(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    report_file_id: UUID
    evidences: list[Evidence] = Field(min_length=1, max_length=30)
    evaluation_file_id: UUID | None = None
    evaluation_score: Decimal | None = Field(
        default=None, ge=0, le=10, max_digits=4, decimal_places=2
    )


class SubmissionReview(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["VERIFIED", "CHANGES_REQUESTED"]
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=3, max_length=2000)


class EvaluationReview(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["VERIFIED", "CHANGES_REQUESTED"]
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_submission_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=3, max_length=2000)
    score: Decimal | None = Field(default=None, ge=0, le=10, max_digits=4, decimal_places=2)
    evaluator_name: str | None = Field(default=None, min_length=2, max_length=200)
    rubric_items: list[RubricItemInput] | None = Field(default=None, max_length=30)
    rubric_json: dict[str, Any] | None = None

    @model_validator(mode="after")
    def verification(self):
        if self.decision == "VERIFIED" and (self.score is None or self.evaluator_name is None):
            raise ValueError("Cần điểm và tên người đánh giá đã được đối chiếu trên phiếu")
        if self.decision == "CHANGES_REQUESTED" and (
            self.score is not None or self.evaluator_name is not None
        ):
            raise ValueError("Yêu cầu bổ sung không được ghi điểm hay người đánh giá đã xác minh")
        return self


class InternshipGradeApprove(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_policy_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    score: Decimal = Field(ge=0, le=10, max_digits=4, decimal_places=2)
    reason: str = Field(min_length=10, max_length=2000)


class InternshipGradeCorrection(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    score: Decimal = Field(ge=0, le=10, max_digits=4, decimal_places=2)
    reason: str = Field(min_length=10, max_length=2000)


class CompanyEvaluationSubmit(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    score: Decimal = Field(ge=0, le=10, max_digits=4, decimal_places=2)
    evaluator_notes: str = Field(min_length=5, max_length=2000)
    signed_file_id: UUID | None = None
    signed_file_name: str | None = Field(default=None, max_length=255)
    rubric_items: list[RubricItemInput] | None = Field(default=None, max_length=30)
    rubric_json: dict[str, Any] | None = None
    outstanding_achievements: str | None = Field(default=None, max_length=2000)
    limitations: str | None = Field(default=None, max_length=2000)


class PlacementTransfer(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    new_enterprise_id: UUID
    source: Literal["PARTNER", "EXTERNAL"] = "EXTERNAL"
    application_id: UUID | None = None
    request_id: UUID | None = None
    start_date: date
    end_date: date
    supervisor_name: str | None = Field(default=None, max_length=200)
    supervisor_email: EmailStr | None = None
    reason: str = Field(min_length=5, max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("Ngày kết thúc phải sau hoặc bằng ngày bắt đầu")
        return self
