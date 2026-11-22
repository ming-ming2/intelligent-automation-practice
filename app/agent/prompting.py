"""LLM 입력에 사용하는 공용 문의 정보와 근거 형식."""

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
    """근거 발췌문에 인용 번호를 부여한다. chunk_ids_for는 번호를 발췌문 ID로 변환한다."""
    blocks = []
    for number, doc in enumerate(docs, start=1):
        heading = " · ".join(part for part in (doc["title"], doc["section"]) if part)
        blocks.append(f"[{number}] {heading}\n{doc['content']}")
    return "\n\n".join(blocks)


def chunk_ids_for(refs: list[int], docs: list[dict[str, Any]]) -> list[str]:
    """인용 번호를 발췌문 ID로 변환한다. 범위 밖 번호는 근거 검증에서 식별할 수 있도록 기록한다."""
    return [
        docs[ref - 1]["chunk_id"] if 1 <= ref <= len(docs) else f"없는 번호 {ref}"
        for ref in dict.fromkeys(refs)
    ]
