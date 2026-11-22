"""재작성 시 담당자 수정 의견 유지(TEST_PLAN 실패 사례 3의 개선 1).

수정 후 근거 검증에 실패해 재작성할 때, 담당자 의견을 넘기지 않으면 수정 요청이 되돌려진다.
"""

from app.agent.nodes.report import rewrite_draft
from app.schemas.case import DraftContent, GuidanceItem

REVIEW_FEEDBACK = "아이를 안전한 곳에서 보호하며 신고하라는 안내를 가장 앞에 두십시오."
VALIDATION_ISSUE = "1번 안내(근거 불일치): 근거에 없는 의무 표현이 있습니다."


def rewrite_input(fake_llm, state):
    fake_llm.responses[DraftContent] = DraftContent(
        summary="공원에서 보호자가 확인되지 않는 아이를 발견하였다.",
        guidance=[GuidanceItem(text="아이를 보호하며 가장 먼저 182로 신고한다.", refs=[1])],
        unconfirmed=[],
    )
    rewrite_draft(state)
    _, _, content = fake_llm.calls[-1]
    return content


def failed_draft_state(found_child_state):
    return found_child_state | {
        "draft_report": {
            "summary": "공원에서 보호자가 확인되지 않는 아이를 발견하였다.",
            "guidance": [{"text": "시설 규정에 따라 조치해야 한다.", "chunk_ids": ["GUIDE-MISSING-RESPONSE-004"]}],
        },
        "validation_result": {"passed": False, "issues": [VALIDATION_ISSUE]},
    }


def test_rewrite_after_revision_keeps_review_feedback(fake_llm, found_child_state):
    state = failed_draft_state(found_child_state) | {
        "review_status": "REVISION_REQUESTED",
        "review_feedback": REVIEW_FEEDBACK,
        "revision_count": 1,
    }

    content = rewrite_input(fake_llm, state)

    assert "[근거 검증 지적 사항]" in content and VALIDATION_ISSUE in content
    assert "[담당자 수정 의견(계속 반영)]" in content and REVIEW_FEEDBACK in content


def test_rewrite_without_review_has_no_feedback_block(fake_llm, found_child_state):
    content = rewrite_input(fake_llm, failed_draft_state(found_child_state))

    assert VALIDATION_ISSUE in content
    assert "담당자 수정 의견" not in content
