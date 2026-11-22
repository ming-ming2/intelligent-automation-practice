from typing import Any

from app import llm
from app.agent.prompting import case_brief
from app.agent.state import SafeFindState
from app.agent.trace import step
from app.config import settings
from app.privacy import redact_identifiers
from app.rag import retriever
from app.schemas.case import RefinedQueries

REFINE_INSTRUCTIONS = """\
아래 필수 근거 항목을 공식 문서에서 찾지 못했다. 항목마다 검색어를 1~2개 만든다.
- 이전 검색어를 그대로 반복하지 않는다.
- 법령 용어(실종아동등, 보호자, 신고 등)와 시민 안내에 쓰이는 일상 표현을 함께 쓴다.
"""


def retrieve_guidance(state: SafeFindState) -> dict[str, Any]:
    """새 검색 결과를 이전에 채택한 근거와 병합하고 검색 차수를 기록한다."""
    queries = list(dict.fromkeys(search_text(query) for query in state["search_queries"] if query.strip()))
    found, searches = retriever.search(queries)
    relevant_ids = set(state.get("evidence_assessment", {}).get("relevant_chunk_ids", []))
    kept = [doc for doc in state["retrieved_docs"] if doc["chunk_id"] in relevant_ids]
    return {
        "retrieved_docs": retriever.merge(kept, found),
        "used_search_queries": [*state.get("used_search_queries", []), *queries],
        "retrieval_rounds": [
            *state.get("retrieval_rounds", []),
            {"round": state["retry_count"] + 1, "model": settings.openai_embedding_model, "queries": searches},
        ],
        **step("retrieve_guidance", f"검색어 {len(queries)}개 · 검색한 문서 조각 {len(found)}개"),
    }


def refine_search(state: SafeFindState) -> dict[str, Any]:
    """근거를 확보하지 못한 항목에 대해 새 검색어를 만든다."""
    attempt = state["retry_count"] + 1
    missing = state["evidence_assessment"]["missing_topics"]
    previous = list(dict.fromkeys(
        search_text(query) for query in [*state.get("used_search_queries", []), *state["search_queries"]]
    ))
    refined = llm.ask(
        RefinedQueries,
        REFINE_INSTRUCTIONS,
        f"{case_brief(state)}\n\n찾지 못한 항목: {', '.join(missing)}\n"
        f"이전 검색어: {', '.join(previous)}",
    )
    seen = {query.casefold() for query in previous}
    queries = []
    for raw_query in refined.queries:
        query = search_text(raw_query)
        if query and query.casefold() not in seen:
            queries.append(query)
            seen.add(query.casefold())
    if not queries:
        reason = f"새 검색어를 만들지 못했습니다. 근거가 부족한 항목: {', '.join(missing)}"
        return {
            "search_queries": [],
            "hold_reason": reason,
            **step("refine_search", reason),
        }
    return {
        "search_queries": queries,
        "retry_count": attempt,
        **step("refine_search", f"{attempt}차 재검색: {', '.join(missing)}"),
    }


def search_text(query: str) -> str:
    return " ".join(redact_identifiers(query).split())
