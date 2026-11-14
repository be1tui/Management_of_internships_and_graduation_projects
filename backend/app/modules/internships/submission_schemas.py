from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, HttpUrl, model_validator

from app.modules.auth.schemas import Input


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
    evaluation_file_id: UUID
    evaluation_score: Decimal | None = Field(
        default=None, ge=0, le=10, max_digits=4, decimal_places=2
    )


class SubmissionReview(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["VERIFIED", "CHANGES_REQUESTED"]
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=3, max_length=2000)
