"""LangGraph 분기 함수와 반복 한도. 조건과 종료 상태는 ARCHITECTURE 3절을 참조한다."""

from typing import Literal

from app.agent.state import SafeFindState

MAX_RETRIES = 2
MAX_REWRITES = 2
MAX_REVISIONS = 2
MAX_CLARIFICATIONS = 2

URGENT_CASE_TYPES = {"FOUND_CHILD", "MISSING_CHILD", "MISSING_ELDERLY", "MISSING_ADULT"}


def route_urgency(state: SafeFindState) -> Literal["emergency", "normal"]:
    return "emergency" if state["is_urgent"] else "normal"


def route_after_emergency(state: SafeFindState) -> Literal["classify", "check_info"]:
    """분류 전 안내는 문의 분류로, 분류 후 안내는 필수 정보 확인으로 연결한다."""
    return "check_info" if "case_type" in state else "classify"


def route_after_classify(state: SafeFindState) -> Literal["emergency", "check_info", "hold"]:
    if state["case_type"] in URGENT_CASE_TYPES and not state["is_urgent"]:
        return "emergency"
    if state["case_type"] == "OTHER":
        return "hold"
    return "check_info"


def route_required_info(state: SafeFindState) -> Literal["ask", "lookup", "hold"]:
    if not state["missing_information"]:
        return "lookup"
    return "ask" if state["clarification_count"] < MAX_CLARIFICATIONS else "hold"


def route_after_answer(state: SafeFindState) -> Literal["recheck", "hold"]:
    return "hold" if state.get("hold_reason") else "recheck"


def route_evidence(state: SafeFindState) -> Literal["draft", "retry", "hold"]:
    if state["evidence_sufficient"]:
        return "draft"
    return "retry" if state["retry_count"] < MAX_RETRIES else "hold"


def route_refined_search(state: SafeFindState) -> Literal["search", "hold"]:
    return "search" if state["search_queries"] else "hold"


def route_validation(state: SafeFindState) -> Literal["review", "rewrite", "hold"]:
    if state["validation_result"]["passed"]:
        return "review"
    return "rewrite" if state["rewrite_count"] < MAX_REWRITES else "hold"


def route_review(state: SafeFindState) -> Literal["approve", "revise", "hold"]:
    if state["review_status"] == "APPROVED":
        return "approve"
    if state["review_status"] == "REVISION_REQUESTED" and state["revision_count"] < MAX_REVISIONS:
        return "revise"
    return "hold"
