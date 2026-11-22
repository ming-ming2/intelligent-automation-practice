from typing import Any

from langgraph.types import interrupt

from app.agent.state import SafeFindState
from app.agent.trace import step

REVIEW_DECISIONS = {"APPROVED", "REVISION_REQUESTED", "REJECTED"}


def human_review(state: SafeFindState) -> dict[str, Any]:
    """보고서 초안을 제시하고 담당자 검토를 기다린다.

    결정과 의견은 Command(resume={"status": ..., "feedback": ...})로 받는다.
    """
    decision = interrupt(
        {
            "kind": "review",
            "draft_report": state["draft_report"],
            "validation_result": state["validation_result"],
        }
    )
    status = decision.get("status")
    if status not in REVIEW_DECISIONS:
        raise ValueError(f"알 수 없는 검토 결정: {status}")
    feedback = str(decision.get("feedback") or "").strip()
    return {
        "review_status": status,
        "review_feedback": feedback,
        "review_history": [{"status": status, "feedback": feedback}],
        **step("human_review", f"담당자 결정: {status}"),
    }
