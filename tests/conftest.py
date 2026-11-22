"""단위 테스트 공용 픽스처. LLM 호출을 미리 지정한 응답으로 대체한다."""

from typing import Any

import pytest

from app import llm
from app.agent.state import initial_state

FOUND_GUIDE_DOC = {
    "chunk_id": "GUIDE-MISSING-RESPONSE-004",
    "document_id": "GUIDE-MISSING-RESPONSE",
    "title": "안전Dream 실종예방 및 발견 시 대처법",
    "source_type": "official_guidance",
    "publisher": "경찰청 안전Dream",
    "source_url": "https://www.safe182.go.kr/cont/homeLogContents.do?contentsNm=182_miss_main",
    "section": "",
    "version": "",
    "retrieved_at": "2026-11-21",
    "content": "가장 먼저 경찰청 실종아동 찾기센터(국번없이 182)로 신고합니다.",
    "score": 0.8,
    "query": "길 잃은 아이를 발견했을 때 182 112 신고",
}


class FakeLLM:
    """스키마별 응답을 반환하고 호출 인수를 calls에 기록한다."""

    def __init__(self) -> None:
        self.responses: dict[type, Any] = {}
        self.calls: list[tuple[type, str, str]] = []

    def __call__(self, schema: type, instructions: str, content: str) -> Any:
        self.calls.append((schema, instructions, content))
        return self.responses[schema]


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> FakeLLM:
    fake = FakeLLM()
    monkeypatch.setattr(llm, "ask", fake)
    return fake


@pytest.fixture
def found_child_state() -> dict[str, Any]:
    """발견 아동 사례에서 근거 판단을 완료한 뒤의 상태."""
    return initial_state("공원에서 혼자 울고 있는 어린아이를 발견했습니다.", "UT-FOUND-CHILD") | {
        "case_type": "FOUND_CHILD",
        "case_summary": "공원에서 보호자가 확인되지 않는 아이를 발견하였다.",
        "case_facts": {"seen_place": "공원"},
        "retrieved_docs": [FOUND_GUIDE_DOC],
        "evidence_assessment": {
            "covered": {"신고 채널": [FOUND_GUIDE_DOC["chunk_id"]]},
            "missing_topics": [],
            "relevant_chunk_ids": [FOUND_GUIDE_DOC["chunk_id"]],
        },
        "evidence_sufficient": True,
    }
