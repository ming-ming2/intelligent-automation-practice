"""성인 실종 문의의 추가 질문부터 근거 검색·검토 승인까지 검증한다."""

import pytest
from langgraph.types import Command

from app.agent.graph import build_graph
from app.agent.state import initial_state
from app.rag import retriever
from app.rag.article_scopes import applies_to
from app.schemas.case import (
    CaseAnalysis, CaseFacts, ClaimCheck, DraftContent, EvidenceCoverage,
    GuidanceItem, ReportCheck, TopicEvidence,
)


@pytest.mark.parametrize("input_text", [
    "집나간 영식이형좀 찾아주세요",
    "집나간 영식이형이 실종됐어요 찾아주세요",
])
def test_adult_missing_case_asks_for_facts_and_completes_after_review(
    fake_llm, monkeypatch, found_child_state, input_text,
):
    facts = CaseFacts(
        subject="영식이형", seen_at=None, seen_place=None,
        appearance=None, current_state="귀가하지 않음",
    )
    fake_llm.responses[CaseAnalysis] = CaseAnalysis(
        case_type="MISSING_ADULT", summary="지인이 귀가하지 않아 찾고 있다.",
        facts=facts, public_lookup="SEARCH", search_queries=["성인 가출 신고"],
    )
    fake_llm.responses[CaseFacts] = facts.model_copy(update={
        "seen_at": "오늘 오후 3시", "seen_place": "인천 집 앞",
    })
    docs = [
        {
            **found_child_state["retrieved_docs"][0],
            "document_id": "RULE-MISSING-PERSON-AFFAIRS", "chunk_id": f"RULE-{article}",
            "section": f"제{article}조", "content": content,
        }
        for article, content in [
            (15, "가출인 신고는 관할에 관계없이 접수하여야 한다."),
            (16, "경찰서장은 가출인을 발견하기 위해 지속적으로 추적한다."),
            (14, "찾는실종아동등의 신고를 접수하여 현장에 출동한 경찰관의 정보 요청 절차"),
        ]
    ]
    searches = []

    def search(queries):
        searches.extend(queries)
        return docs, []

    monkeypatch.setattr(retriever, "search", search)
    fake_llm.responses[EvidenceCoverage] = EvidenceCoverage(topics=[
        TopicEvidence(topic_number=1, refs=[1]), TopicEvidence(topic_number=2, refs=[2]),
    ])
    fake_llm.responses[DraftContent] = DraftContent(
        summary="지인이 귀가하지 않아 찾고 있다.",
        guidance=[GuidanceItem(text="가출인 신고는 관할에 관계없이 접수한다.", refs=[1])],
        unconfirmed=["정확한 나이와 보호자 여부는 확인되지 않았다."],
    )
    fake_llm.responses[ReportCheck] = ReportCheck(checks=[
        ClaimCheck(index=1, supported=True, applicable=True, reason=""),
    ])
    graph = build_graph()
    config = {"configurable": {"thread_id": "adult-case"}}
    graph.invoke(initial_state(input_text, "adult-case"), config)
    snapshot = graph.get_state(config)
    assert snapshot.interrupts[0].value == {
        "kind": "clarification",
        "questions": ["마지막으로 본 시각은 언제입니까?", "마지막으로 본 장소는 어디입니까?"],
    }
    assert snapshot.values["is_urgent"] is True
    assert snapshot.values["public_lookup"] == "NONE"

    graph.invoke(Command(resume={"answer": "오늘 오후 3시 인천 집 앞에서 봤어요"}), config)
    snapshot = graph.get_state(config)
    assert snapshot.interrupts[0].value["kind"] == "review"
    assert snapshot.values["api_status"] == "SKIPPED"
    assert snapshot.values["evidence_assessment"]["excluded_chunk_ids"] == ["RULE-14"]
    assert any("가출인" in query for query in searches)

    graph.invoke(Command(resume={"status": "APPROVED", "feedback": ""}), config)
    snapshot = graph.get_state(config)
    assert not snapshot.next
    assert snapshot.values["execution_status"] == "COMPLETED"
    assert snapshot.values["final_report"]["case_type"] == "MISSING_ADULT"
    assert "hold_case" not in [entry["node"] for entry in snapshot.values["execution_trace"]]


@pytest.mark.parametrize(("article", "allowed"), [(14, False), (15, True), (16, True)])
def test_adult_case_uses_runaway_articles(article, allowed):
    doc = {"document_id": "RULE-MISSING-PERSON-AFFAIRS", "section": f"제{article}조"}
    assert applies_to(doc, "MISSING_ADULT") is allowed


def test_unrelated_inquiry_still_goes_to_hold(fake_llm):
    fake_llm.responses[CaseAnalysis] = CaseAnalysis(
        case_type="OTHER", summary="날씨 문의", public_lookup="NONE", search_queries=[],
        facts=CaseFacts(subject=None, seen_at=None, seen_place=None, appearance=None, current_state=None),
    )
    result = build_graph().invoke(
        initial_state("오늘 날씨 알려주세요", "unrelated"),
        {"configurable": {"thread_id": "unrelated"}},
    )
    assert result["execution_status"] == "ON_HOLD"
    assert result["case_type"] == "OTHER"
