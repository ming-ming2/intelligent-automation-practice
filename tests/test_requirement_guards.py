from unittest.mock import Mock

import pytest

from app import llm
from app.agent.nodes.retrieve import refine_search
from app.agent.nodes.validate import validate_report
from app.agent.routing import route_refined_search, route_validation
from app.schemas.case import ClaimCheck, RefinedQueries, ReportCheck


def test_model_receives_masked_user_text(monkeypatch):
    model = Mock()
    monkeypatch.setattr(llm, "chat_model", lambda: model)
    llm.ask(
        RefinedQueries,
        "instructions",
        "이름은 김민수입니다. 010-1234-5678, person@example.test, 900101-1234567, 새빛길 12-3",
    )
    model.with_structured_output.return_value.invoke.assert_called_once_with(
        [
            ("system", "instructions"),
            ("human", "이름은 [이름]입니다. [전화번호], [이메일], [주민등록번호], 새빛길 [상세 주소]"),
        ]
    )


@pytest.mark.parametrize(
    ("indices", "route"),
    [([], "rewrite"), ([1], "rewrite"), ([1, 2, 2], "rewrite"), ([1, 2, 3], "rewrite"), ([2, 1], "review")],
)
def test_validation_requires_exactly_one_check_per_claim(fake_llm, found_child_state, indices, route):
    chunk_id = found_child_state["retrieved_docs"][0]["chunk_id"]
    state = found_child_state | {
        "draft_report": {"guidance": [{"text": text, "chunk_ids": [chunk_id]} for text in ("안내 A", "안내 B")]},
    }
    fake_llm.responses[ReportCheck] = ReportCheck(
        checks=[ClaimCheck(index=index, supported=True, applicable=True, reason="") for index in indices],
    )
    assert route_validation(state | validate_report(state)) == route


@pytest.mark.parametrize(("candidate", "route"), [("새 검색어", "search"), ("RAG 최초", "hold")])
def test_refinement_skips_all_previously_used_queries(fake_llm, found_child_state, candidate, route):
    state = found_child_state | {
        "search_queries": ["직전 검색"],
        "used_search_queries": ["RAG 최초", "직전 검색"],
        "evidence_assessment": {"missing_topics": ["신고 채널"]},
        "retry_count": 1,
    }
    fake_llm.responses[RefinedQueries] = RefinedQueries(
        queries=[" rag  최초 ", "직전 검색", candidate, candidate, " "],
    )
    result = refine_search(state)
    assert route_refined_search(state | result) == route
    if route == "search":
        assert result["search_queries"] == [candidate]
        assert result["retry_count"] == 2
    else:
        assert result["search_queries"] == []
        assert "신고 채널" in result["hold_reason"]
        assert (state | result)["retry_count"] == 1
