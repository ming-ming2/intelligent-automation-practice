"""여러 Node가 LLM에 함께 넘기는 문의·근거 서술."""

from typing import Any

from app.agent.case_profiles import profile_for
from app.agent.state import SafeFindState

FACT_LABELS = {
    "subject": "대상자",
    "seen_at": "시각",
    "seen_place": "장소",
    "appearance": "인상착의",
    "current_state": "현재 상황",
}


def case_brief(state: SafeFindState) -> str:
    lines = [
        f"문의 원문: {state['input_text']}",
        f"문의 유형: {state['case_type']}",
    ]
    if profile := profile_for(state["case_type"]):
        lines += [f"법적 구분: {profile.legal_status}", f"신고자: {profile.reporter}"]
    lines.append(f"요약: {state.get('case_summary', '')}")
    facts = state.get("case_facts", {})
    lines += [f"{label}: {facts[key]}" for key, label in FACT_LABELS.items() if facts.get(key)]
    lines += [f"추가 답변: {answer}" for answer in state.get("clarification_answers", [])]
    if state["missing_information"]:
        lines.append("확인되지 않은 정보: " + ", ".join(state["missing_information"]))
    return "\n".join(lines)


def evidence_brief(docs: list[dict[str, Any]]) -> str:
    """조각마다 [번호]를 붙인다.

    LLM은 chunk_id 대신 이 번호로 인용하고, chunk_ids_for가 chunk_id로 되돌린다.
    식별자를 모델에게 적게 하면 없는 값을 지어낸다.
    """
    blocks = []
    for number, doc in enumerate(docs, start=1):
        heading = " · ".join(part for part in (doc["title"], doc["section"]) if part)
        blocks.append(f"[{number}] {heading}\n{doc['content']}")
    return "\n\n".join(blocks)


def chunk_ids_for(refs: list[int], docs: list[dict[str, Any]]) -> list[str]:
    """범위를 벗어난 번호는 버리지 않고 표시를 남겨, 근거 검증에서 걸리게 한다."""
    return [
        docs[ref - 1]["chunk_id"] if 1 <= ref <= len(docs) else f"없는 번호 {ref}"
        for ref in dict.fromkeys(refs)
    ]
