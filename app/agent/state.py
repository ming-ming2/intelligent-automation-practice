"""LangGraph 사례 상태와 초기값. 필드 정의는 ARCHITECTURE 4절을 참조한다."""

import operator
from typing import Annotated, Any, Literal, NotRequired, TypedDict

from app.schemas.case import CaseType, PublicLookup

ReviewStatus = Literal[
    "NOT_STARTED",
    "WAITING_REVIEW",
    "APPROVED",
    "REVISION_REQUESTED",
    "REJECTED",
]
ApiStatus = Literal["SUCCESS", "NO_RESULT", "FAILED", "SKIPPED"]
ExecutionStatus = Literal["RUNNING", "COMPLETED", "ON_HOLD", "EMERGENCY_ONLY"]


class SafeFindState(TypedDict):
    # 기본 입력
    input_text: str
    case_type: CaseType
    is_urgent: bool
    missing_information: list[str]

    # 외부 데이터 및 RAG
    api_results: list[dict[str, Any]]
    retrieved_docs: list[dict[str, Any]]
    evidence_sufficient: bool
    retry_count: int

    # 보고서 생성 및 검토
    draft_report: dict[str, Any] | None
    validation_result: dict[str, Any]
    review_status: ReviewStatus
    final_report: dict[str, Any] | None

    case_id: NotRequired[str]
    api_status: NotRequired[ApiStatus]
    revision_count: NotRequired[int]
    review_feedback: NotRequired[str]
    search_queries: NotRequired[list[str]]
    used_search_queries: NotRequired[list[str]]
    retrieval_rounds: NotRequired[list[dict[str, Any]]]
    evidence_rounds: NotRequired[list[dict[str, Any]]]
    execution_status: NotRequired[ExecutionStatus]
    user_notice: NotRequired[str]
    execution_trace: Annotated[list[dict[str, Any]], operator.add]
    # 최신 결과 필드와 별도로 검증·검토 이력을 누적한다.
    validation_history: Annotated[list[dict[str, Any]], operator.add]
    review_history: Annotated[list[dict[str, Any]], operator.add]

    # 문의 처리 중에 갱신하는 상태
    case_summary: NotRequired[str]
    case_facts: NotRequired[dict[str, Any]]
    public_lookup: NotRequired[PublicLookup]
    emergency_notice: NotRequired[str]
    clarification_answers: NotRequired[list[str]]
    clarification_count: NotRequired[int]
    evidence_assessment: NotRequired[dict[str, Any]]
    rewrite_count: NotRequired[int]
    hold_reason: NotRequired[str]


def initial_state(input_text: str, case_id: str) -> dict[str, Any]:
    """새 사례의 상태를 초기화한다. case_type의 존재 여부로 분류 완료를 판단한다."""
    return {
        "case_id": case_id,
        "input_text": input_text,
        "is_urgent": False,
        "missing_information": [],
        "api_results": [],
        "retrieved_docs": [],
        "evidence_sufficient": False,
        "retry_count": 0,
        "draft_report": None,
        "validation_result": {},
        "review_status": "NOT_STARTED",
        "final_report": None,
        "revision_count": 0,
        "rewrite_count": 0,
        "clarification_count": 0,
        "execution_status": "RUNNING",
        "execution_trace": [],
        "validation_history": [],
        "review_history": [],
    }
