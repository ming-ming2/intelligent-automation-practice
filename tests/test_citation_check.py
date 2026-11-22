"""TC-07. 보고서의 인용 오류(존재하지 않는 근거 번호)를 감지하고 재작성으로 보낸다."""

from app.agent.graph import build_graph
from app.agent.nodes.report import create_draft
from app.agent.nodes.validate import validate_report
from app.agent.routing import MAX_REWRITES, route_validation
from app.schemas.case import DraftContent, GuidanceItem


def test_out_of_range_reference_is_caught_and_routed_to_rewrite(fake_llm, found_child_state):
    fake_llm.responses[DraftContent] = DraftContent(
        summary="공원에서 보호자가 확인되지 않는 아이를 발견하였다.",
        guidance=[GuidanceItem(text="가장 먼저 182로 신고한다.", refs=[7])],
        unconfirmed=[],
    )
    state = found_child_state | create_draft(found_child_state)
    assert state["draft_report"]["guidance"][0]["chunk_ids"] == ["없는 번호 7"]

    result = validate_report(state)

    assert result["validation_result"]["passed"] is False
    assert "1번 안내가 검색되지 않은 근거(없는 번호 7)를 인용했습니다." in result["validation_result"]["issues"]
    # 규칙 검사에서 걸리면 LLM 검증을 부르지 않는다. 호출은 초안 작성 1회뿐이다.
    assert [schema for schema, _, _ in fake_llm.calls] == [DraftContent]
    assert route_validation(state | result) == "rewrite"


def test_citation_failure_goes_to_hold_after_rewrite_limit(found_child_state):
    state = found_child_state | {
        "validation_result": {"passed": False, "issues": ["1번 안내가 검색되지 않은 근거(없는 번호 7)를 인용했습니다."]},
        "rewrite_count": MAX_REWRITES,
    }
    assert route_validation(state) == "hold"


def test_rewritten_draft_is_validated_again():
    edges = {(edge.source, edge.target) for edge in build_graph().get_graph().edges}
    assert ("rewrite_draft", "validate_report") in edges
