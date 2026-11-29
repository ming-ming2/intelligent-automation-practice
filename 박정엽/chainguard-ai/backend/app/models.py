from typing import Literal
from pydantic import BaseModel, Field, model_validator


class CaseInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    address: str = Field(pattern=r"^0x[0-9a-fA-F]{40}$")
    reason: str = Field(min_length=3, max_length=2000)
    start_block: int = Field(default=0, ge=0)
    end_block: int = Field(default=99999999, ge=0)
    mode: Literal["snapshot", "live"] = "snapshot"
    initial_query: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def check_range(self):
        if self.end_block < self.start_block:
            raise ValueError("종료 블록은 시작 블록보다 크거나 같아야 합니다")
        self.address = self.address.lower()
        return self


class ReviewInput(BaseModel):
    decision: Literal["approve", "investigate", "defer"]
    comment: str = Field(min_length=3, max_length=2000)
    reviewer: str = Field(default="데모 검토자", min_length=1, max_length=100)
    evidence_status: Literal["unverified", "document_checked"] = "unverified"


class GapDecision(BaseModel):
    action: Literal["rewrite", "expand", "report"]
    reason: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    target_address: str = ""
    missing_information: list[str] = Field(default_factory=list)


class QueryDecision(BaseModel):
    query: str = Field(min_length=3, max_length=500)


class ReportNarrative(BaseModel):
    summary: str
    evidence_ids: list[str]
