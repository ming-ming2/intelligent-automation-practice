from typing import Any

from langgraph.types import interrupt

from app.agent.state import SafeFindState
from app.agent.trace import step

REVIEW_DECISIONS = {"APPROVED", "REVISION_REQUESTED", "REJECTED"}


def human_review(state: SafeFindState) -> dict[str, Any]:
    """초안을 내보내고 실행을 멈춘다.

    결정은 Command(resume={"status": ..., "feedback": ...})로 받는다.
    검토 불가는 REJECTED로 보낸다.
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
