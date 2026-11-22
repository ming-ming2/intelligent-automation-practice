"""보고서 초안 작성·재작성·수정·확정. 보고서 항목은 설계 문서 14장의 권장 구성을 따른다."""

from typing import Any

from app import llm
from app.agent.case_profiles import MISAPPLICATION_EXAMPLES
from app.agent.prompting import case_brief, chunk_ids_for, evidence_brief
from app.agent.state import SafeFindState
from app.agent.trace import step
from app.schemas.case import DraftContent

WRITING_RULES = f"""\
- 이 사안의 법적 구분과 신고자 역할에 적용되는 근거만 안내로 쓴다. 적용 대상이 다른 근거는
  쓰지 않는다. 예: {MISAPPLICATION_EXAMPLES}.
- 법적 구분과 신고자 역할은 근거를 고르는 판단 기준이다. 요약이나 안내 문장에 옮겨 쓰지 않는다.
- 대응 안내(guidance)에는 제공된 근거 문서에 적힌 내용만 쓴다.
  안내마다 근거 문서의 번호를 refs에 하나 이상 넣는다.
- 조문 번호나 문서명을 지어내지 않는다. 근거 문서에 없는 내용은 안내에 쓰지 않고
  unconfirmed에 확인이 필요한 사항으로 적는다.
- 실종자의 신원을 추정하거나 동일인이라고 판단하지 않는다.
- 신고가 접수되었다거나 경찰이 조치했다고 쓰지 않는다.
- 보고서 문체(~한다, ~해야 한다)로 쓴다.
"""

DRAFT_INSTRUCTIONS = f"너는 실종 업무 담당자가 검토할 보고서 초안을 쓴다.\n{WRITING_RULES}"
REVISE_INSTRUCTIONS = (
    f"너는 지적 사항을 반영해 보고서 초안을 고친다.\n{WRITING_RULES}"
    "- 지적 사항과 관계없는 안내는 유지한다.\n"
)

API_NOTICES = {
    "SUCCESS": "관련 공개 기록이 조회되었습니다. 동일인 여부는 판단하지 않습니다.",
    "NO_RESULT": "지정 조건에서 공개 검색 결과가 없습니다.",
    "FAILED": "공개정보 조회에 실패했습니다.",
    "SKIPPED": "공개 API를 조회하지 않았습니다.",
}


def create_draft(state: SafeFindState) -> dict[str, Any]:
    docs = relevant_docs(state)
    content = f"{case_brief(state)}\n\n[근거 문서]\n{evidence_brief(docs)}"
    if feedback := state.get("review_feedback"):
        content += f"\n\n[담당자 의견]\n{feedback}"
    draft = llm.ask(DraftContent, DRAFT_INSTRUCTIONS, content)
    return {
        "draft_report": assemble_report(state, draft, docs),
        **step("create_draft", f"대응 안내 {len(draft.guidance)}건 작성"),
    }


def rewrite_draft(state: SafeFindState) -> dict[str, Any]:
    """근거 검증에 실패한 초안을 지적 사항대로 고친다. 근거는 이미 충분하므로 재검색하지 않는다.

    담당자 수정 의견이 있으면 함께 넘긴다. 빠뜨리면 수정 후 재작성에서 담당자의 요청이
    되돌려진다(TEST_PLAN 실패 사례 3).
    """
    issues = state["validation_result"]["issues"]
    feedbacks = {"근거 검증 지적 사항": "\n".join(issues)}
    if review_feedback := state.get("review_feedback"):
        feedbacks["담당자 수정 의견(계속 반영)"] = review_feedback
    rewrite = state["rewrite_count"] + 1
    return {
        "draft_report": rewritten(state, feedbacks),
        "rewrite_count": rewrite,
        **step("rewrite_draft", f"{rewrite}차 재작성 · 검증 결과 {len(issues)}건 반영"),
    }


def revise_report(state: SafeFindState) -> dict[str, Any]:
    revision = state["revision_count"] + 1
    return {
        "draft_report": rewritten(state, {"담당자 수정 의견": state["review_feedback"]}),
        "revision_count": revision,
        **step("revise_report", f"{revision}차 수정 · 담당자 의견 반영"),
    }


def finalize_report(state: SafeFindState) -> dict[str, Any]:
    final_report = {
        **state["draft_report"],
        "validation": state["validation_result"],
        "validation_history": state["validation_history"],
        "review_history": state["review_history"],
        "status": "COMPLETED",
    }
    return {
        "final_report": final_report,
        "execution_status": "COMPLETED",
        **step("finalize_report", "담당자 승인으로 최종 보고서 확정"),
    }


def rewritten(state: SafeFindState, feedbacks: dict[str, str]) -> dict[str, Any]:
    """feedbacks의 각 항목(제목: 내용)을 지적 사항으로 넘겨 현재 초안을 고친다."""
    docs = relevant_docs(state)
    number_of = {doc["chunk_id"]: number for number, doc in enumerate(docs, start=1)}
    current = state["draft_report"]
    guidance = "\n".join(
        f"- {item['text']} {[number_of.get(cid, cid) for cid in item['chunk_ids']]}"
        for item in current["guidance"]
    )
    feedback_blocks = "\n\n".join(f"[{title}]\n{content}" for title, content in feedbacks.items())
    draft = llm.ask(
        DraftContent,
        REVISE_INSTRUCTIONS,
        f"{case_brief(state)}\n\n[현재 초안]\n요약: {current['summary']}\n{guidance}"
        f"\n\n{feedback_blocks}\n\n[근거 문서]\n{evidence_brief(docs)}",
    )
    return assemble_report(state, draft, docs)


def relevant_docs(state: SafeFindState) -> list[dict[str, Any]]:
    relevant_ids = set(state["evidence_assessment"]["relevant_chunk_ids"])
    return [doc for doc in state["retrieved_docs"] if doc["chunk_id"] in relevant_ids]


def assemble_report(state: SafeFindState, draft: DraftContent, docs: list[dict[str, Any]]) -> dict[str, Any]:
    """LLM이 쓴 부분(요약·안내·미확인 사항)에 State의 사실 정보를 붙인다.

    안내의 근거 번호(refs)는 LLM에 보여 준 docs의 순서대로 chunk_id로 바꾼다.
    """
    guidance = [{"text": item.text, "chunk_ids": chunk_ids_for(item.refs, docs)} for item in draft.guidance]
    docs_by_id = {doc["chunk_id"]: doc for doc in docs}
    cited_ids = dict.fromkeys(cid for item in guidance for cid in item["chunk_ids"])
    return {
        "case_id": state.get("case_id"),
        "case_type": state["case_type"],
        "summary": draft.summary,
        "emergency": {
            "provided": "emergency_notice" in state,
            "notice": state.get("emergency_notice", ""),
        },
        "public_api": public_api_section(state),
        "guidance": guidance,
        "sources": [source_entry(docs_by_id[cid]) for cid in cited_ids if cid in docs_by_id],
        "unconfirmed": draft.unconfirmed,
    }


def public_api_section(state: SafeFindState) -> dict[str, Any]:
    status = state.get("api_status", "SKIPPED")
    section: dict[str, Any] = {"status": status, "notice": API_NOTICES[status]}
    if state["api_results"]:
        result = state["api_results"][0]
        section |= {
            "target": result["target"],
            "conditions": result["conditions"],
            "queried_at": result["queried_at"],
            "total_count": result["total_count"],
            "items": result["items"],
            "error": result["error"],
            "attribution": "자료 출처: 경찰청",
        }
    return section


def source_entry(doc: dict[str, Any]) -> dict[str, Any]:
    keys = ("chunk_id", "title", "section", "publisher", "source_url", "version", "retrieved_at")
    return {key: doc[key] for key in keys}
