"""LLM이 돌려주는 구조화된 출력의 형식.

OpenAI structured output(strict)에 맞추기 위해 모든 필드를 필수로 두고,
값이 없을 수 있는 필드는 None을 허용하는 타입으로 둔다.
"""

from typing import Literal

from pydantic import BaseModel, Field

CaseType = Literal[
    "FOUND_CHILD",
    "MISSING_CHILD",
    "MISSING_ELDERLY",
    "SIGHTING_REPORT",
    "GENERAL_INQUIRY",
    "OTHER",
]

PublicLookup = Literal["ALERT", "SEARCH", "NONE"]


class CaseFacts(BaseModel):
    subject: str | None = Field(description="대상자 설명(나이, 성별, 치매 등 특성). 원문에 없으면 null")
    seen_at: str | None = Field(description="실종·발견·목격 시각. 원문에 없으면 null")
    seen_place: str | None = Field(description="실종·발견·목격 장소. 원문에 없으면 null")
    appearance: str | None = Field(description="옷차림 등 인상착의. 원문에 없으면 null")
    current_state: str | None = Field(description="현재 상황(보호 중, 연락 두절 등). 원문에 없으면 null")


class CaseAnalysis(BaseModel):
    case_type: CaseType
    summary: str = Field(description="문의 내용 요약. 원문에 없는 사실을 더하지 않는다")
    facts: CaseFacts
    public_lookup: PublicLookup
    search_queries: list[str] = Field(description="공식 법령·대응 지침에서 찾을 검색어 2~3개")


class TopicEvidence(BaseModel):
    topic_number: int = Field(description="필수 근거 항목 번호")
    refs: list[int] = Field(description="그 항목의 근거가 되는 문서 조각 번호. 없으면 빈 목록")


class EvidenceCoverage(BaseModel):
    topics: list[TopicEvidence]


class RefinedQueries(BaseModel):
    queries: list[str] = Field(description="찾지 못한 항목을 겨냥한 검색어")


class GuidanceItem(BaseModel):
    text: str
    refs: list[int] = Field(description="이 안내의 근거가 된 문서 조각 번호")


class DraftContent(BaseModel):
    summary: str = Field(description="문의 요약")
    guidance: list[GuidanceItem] = Field(description="검토용 대응 안내")
    unconfirmed: list[str] = Field(description="확인되지 않은 정보와 불확실한 사항")


class ClaimCheck(BaseModel):
    index: int = Field(description="안내 번호(1부터)")
    supported: bool = Field(description="인용한 근거 조각의 내용으로 뒷받침되는가")
    applicable: bool = Field(description="그 근거가 이 사안의 법적 구분과 신고자 역할에 적용되는가")
    reason: str


class ReportCheck(BaseModel):
    checks: list[ClaimCheck]
