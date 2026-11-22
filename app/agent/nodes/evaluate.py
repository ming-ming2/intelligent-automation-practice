from typing import Any

from app import llm
from app.agent.case_profiles import MISAPPLICATION_EXAMPLES
from app.agent.evidence_topics import topics_for
from app.agent.prompting import case_brief, chunk_ids_for, evidence_brief
from app.agent.state import SafeFindState
from app.agent.trace import step
from app.rag.article_scopes import applies_to
from app.schemas.case import EvidenceCoverage

EVALUATE_INSTRUCTIONS = f"""\
필수 근거 항목마다, 그 항목에 대해 이 사안에 바로 적용할 수 있는 내용을 담은
문서 조각의 번호를 고른다.
- 이 사안의 법적 구분과 신고자 역할에 적용되는 조각만 고른다. 적용 대상이 다른 조각은
  주제가 같아도 고르지 않는다. 예: {MISAPPLICATION_EXAMPLES}.
- 해당하는 조각이 없으면 빈 목록으로 둔다.
- 항목과 관계없는 내용은 판단하지 않는다.
"""


def evaluate_evidence(state: SafeFindState) -> dict[str, Any]:
    """필수 근거 항목이 모두 채워졌을 때만 충분으로 본다. 판단은 규칙이 하고 LLM은 대응만 고른다.

    이 유형에 적용되지 않는 조문(article_scopes)은 LLM에게 보여 주기 전에 뺀다.
    """
    case_type = state["case_type"]
    docs = [doc for doc in state["retrieved_docs"] if applies_to(doc, case_type)]
    included_ids = {doc["chunk_id"] for doc in docs}
    excluded_ids = [doc["chunk_id"] for doc in state["retrieved_docs"] if doc["chunk_id"] not in included_ids]
    topics = topics_for(case_type)
    covered: dict[str, list[str]] = {topic.name: [] for topic in topics}

    if docs:
        topic_list = "\n".join(f"{number}. {topic.name}" for number, topic in enumerate(topics, start=1))
        coverage = llm.ask(
            EvidenceCoverage,
            EVALUATE_INSTRUCTIONS,
            f"{case_brief(state)}\n\n[필수 근거 항목]\n{topic_list}\n\n[문서 조각]\n{evidence_brief(docs)}",
        )
        retrieved_ids = {doc["chunk_id"] for doc in docs}
        for item in coverage.topics:
            if 1 <= item.topic_number <= len(topics):
                name = topics[item.topic_number - 1].name
                found = [cid for cid in chunk_ids_for(item.refs, docs) if cid in retrieved_ids]
                covered[name] = list(dict.fromkeys(covered[name] + found))

    missing = [name for name, chunk_ids in covered.items() if not chunk_ids]
    assessment = {
        "candidate_chunk_ids": [doc["chunk_id"] for doc in state["retrieved_docs"]],
        "covered": covered,
        "missing_topics": missing,
        "relevant_chunk_ids": list(dict.fromkeys(cid for ids in covered.values() for cid in ids)),
        "excluded_chunk_ids": excluded_ids,
    }
    summary = f"필수 근거 {len(topics) - len(missing)}개 확보(전체 {len(topics)}개)"
    if missing:
        summary += f" · 미확보 항목: {', '.join(missing)}"
    if excluded_ids:
        summary += f" · 적용 대상이 다른 조문 조각 {len(excluded_ids)}개 제외"
    return {
        "evidence_sufficient": bool(topics) and not missing,
        "evidence_assessment": assessment,
        "evidence_rounds": [
            *state.get("evidence_rounds", []),
            {"round": state["retry_count"] + 1, **assessment},
        ],
        **step("evaluate_evidence", summary),
    }
