from typing import Any

from app.agent.routing import MAX_CLARIFICATIONS, MAX_REVISIONS
from app.agent.state import SafeFindState
from app.agent.trace import step


def hold_case(state: SafeFindState) -> dict[str, Any]:
    """보고서를 확정하지 못한 경로의 종료. 종료 사유를 결과로 남긴다(설계 문서 3.2)."""
    emergency_only = state.get("case_type") == "OTHER" and state["is_urgent"]
    reason = hold_reason(state)
    return {
        "execution_status": "EMERGENCY_ONLY" if emergency_only else "ON_HOLD",
        "hold_reason": reason,
        "user_notice": reason,
        **step("hold_case", reason),
    }


def hold_reason(state: SafeFindState) -> str:
    """위에서부터 처음 해당하는 사유. 순서가 곧 판정 규칙이다."""
    if reason := state.get("hold_reason"):
        return reason
    if state.get("case_type") == "OTHER":
        if state["is_urgent"]:
            return "긴급 신고를 안내했습니다. 문의가 실종과 관련되지 않아 분석을 종료했습니다."
        return "실종과 관련된 문의가 아니어서 분석을 보류했습니다."
    if state["review_status"] == "REJECTED":
        return "담당자가 보고서를 반려했습니다."
    if state["validation_result"].get("passed") is False:
        return "보고서가 근거 검증을 통과하지 못했습니다."
    if state["review_status"] == "REVISION_REQUESTED" and state["revision_count"] >= MAX_REVISIONS:
        return "보고서 수정 횟수가 한도에 도달했습니다."
    if state["missing_information"] and state["clarification_count"] >= MAX_CLARIFICATIONS:
        return "추가 질문 후에도 필수 정보가 확인되지 않았습니다."
    missing = state.get("evidence_assessment", {}).get("missing_topics", [])
    reason = "현재 검색된 공식 자료만으로 충분한 근거를 확보하지 못했습니다."
    return f"{reason} 확보하지 못한 항목: {', '.join(missing)}" if missing else reason
