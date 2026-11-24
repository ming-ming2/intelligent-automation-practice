from typing import Any, NamedTuple

from langgraph.types import interrupt

from app import llm
from app.agent.state import SafeFindState
from app.agent.trace import step
from app.schemas.case import CaseFacts

FACTS_INSTRUCTIONS = """\
실종 관련 문의의 원문과 추가 답변에서 정보를 옮긴다.
적혀 있지 않은 항목은 null로 둔다. 추측하지 않는다.
"""


class RequiredFact(NamedTuple):
    key: str
    label: str
    question: str


LAST_SEEN = (
    RequiredFact("seen_at", "마지막으로 본 시각", "마지막으로 본 시각은 언제입니까?"),
    RequiredFact("seen_place", "마지막으로 본 장소", "마지막으로 본 장소는 어디입니까?"),
)

REQUIRED_FACTS: dict[str, tuple[RequiredFact, ...]] = {
    "FOUND_CHILD": (RequiredFact("seen_place", "발견 장소", "아이를 발견한 장소는 어디입니까?"),),
    "MISSING_CHILD": LAST_SEEN,
    "MISSING_ELDERLY": LAST_SEEN,
    "MISSING_ADULT": LAST_SEEN,
    "SIGHTING_REPORT": (
        RequiredFact("seen_at", "목격 시각", "목격한 시각은 언제입니까?"),
        RequiredFact("seen_place", "목격 장소", "목격한 장소는 어디입니까?"),
    ),
}


def missing_facts(state: SafeFindState) -> list[RequiredFact]:
    facts = state.get("case_facts", {})
    return [fact for fact in REQUIRED_FACTS.get(state["case_type"], ()) if not facts.get(fact.key)]


def check_required_info(state: SafeFindState) -> dict[str, Any]:
    missing = [fact.label for fact in missing_facts(state)]
    summary = f"필수 정보 부족: {', '.join(missing)}" if missing else "필수 정보 확인 완료"
    return {"missing_information": missing, **step("check_required_info", summary)}


def request_more_info(state: SafeFindState) -> dict[str, Any]:
    """추가 질문을 제시하고 실행을 일시 중단한다. 답변은 Command(resume={"answer": ...})로 받는다."""
    questions = [fact.question for fact in missing_facts(state)]
    reply = interrupt({"kind": "clarification", "questions": questions})
    answer = str(reply.get("answer") or "").strip()
    if not answer:
        return {
            "hold_reason": "추가 질문에 답변이 없어 보류했습니다.",
            **step("request_more_info", "추가 질문에 답변 없음"),
        }

    answers = [*state.get("clarification_answers", []), answer]
    extracted = llm.ask(CaseFacts, FACTS_INSTRUCTIONS, "\n".join([state["input_text"], *answers]))
    previous = state.get("case_facts", {})
    facts = {key: value or previous.get(key) for key, value in extracted.model_dump().items()}
    return {
        "case_facts": facts,
        "clarification_answers": answers,
        "clarification_count": state["clarification_count"] + 1,
        **step("request_more_info", f"추가 답변 {len(answers)}건 반영"),
    }
