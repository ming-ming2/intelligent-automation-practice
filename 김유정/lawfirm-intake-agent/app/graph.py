"""LangGraph Workflow 조립.

START → intake ─┬─(수임 범위 밖)→ out_of_scope_reply → END
                └→ conflict_check ─┬─(현 의뢰인과 충돌)→ conflict_reply → END
                                   └→ sufficiency_check ─┬─(정보 부족)→ ask_client ⏸ → intake (재추출)
                                                         └→ retrieve → grade_retrieval ─┬─(품질 낮음)→ rewrite_query → retrieve
                                                                                        └→ analyze → risk_assess ─┬─(고위험)→ human_review ⏸ → compose
                                                                                                                  └→ compose
                compose → confidentiality_guard ─┬─(통과)→ END
                                                 ├─(위반, 재시도 가능)→ compose
                                                 └─(위반, 재시도 소진)→ redact → END
⏸ = interrupt (Human-in-the-loop)
"""
from __future__ import annotations

from functools import lru_cache

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from . import nodes as n
from .state import AgentState


def build_graph(checkpointer=None):
    g = StateGraph(AgentState)

    g.add_node("intake", n.intake)
    g.add_node("out_of_scope_reply", n.out_of_scope_reply)
    g.add_node("conflict_check", n.conflict_check)
    g.add_node("conflict_reply", n.conflict_reply)
    g.add_node("sufficiency_check", n.sufficiency_check)
    g.add_node("ask_client", n.ask_client)
    g.add_node("retrieve", n.retrieve)
    g.add_node("grade_retrieval", n.grade_retrieval)
    g.add_node("rewrite_query", n.rewrite_query)
    g.add_node("analyze", n.analyze)
    g.add_node("risk_assess", n.risk_assess)
    g.add_node("human_review", n.human_review)
    g.add_node("compose", n.compose)
    g.add_node("confidentiality_guard", n.confidentiality_guard)
    g.add_node("redact", n.redact)

    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", n.route_after_intake,
                            {"out_of_scope": "out_of_scope_reply", "conflict_check": "conflict_check"})
    g.add_edge("out_of_scope_reply", END)
    g.add_conditional_edges("conflict_check", n.route_after_conflict,
                            {"conflict": "conflict_reply", "sufficiency_check": "sufficiency_check"})
    g.add_edge("conflict_reply", END)
    g.add_conditional_edges("sufficiency_check", n.route_after_sufficiency,
                            {"ask_client": "ask_client", "retrieve": "retrieve", "out_of_scope": "out_of_scope_reply"})
    g.add_edge("ask_client", "intake")
    g.add_edge("retrieve", "grade_retrieval")
    g.add_conditional_edges("grade_retrieval", n.route_after_grade,
                            {"rewrite_query": "rewrite_query", "analyze": "analyze"})
    g.add_edge("rewrite_query", "retrieve")
    g.add_edge("analyze", "risk_assess")
    g.add_conditional_edges("risk_assess", n.route_after_risk,
                            {"human_review": "human_review", "compose": "compose"})
    g.add_edge("human_review", "compose")
    g.add_edge("compose", "confidentiality_guard")
    g.add_conditional_edges("confidentiality_guard", n.route_after_guard,
                            {"end": END, "regenerate": "compose", "redact": "redact"})
    g.add_edge("redact", END)

    return g.compile(checkpointer=checkpointer or InMemorySaver())


def _default_checkpointer():
    """웹 UI 에서는 SQLite 에 대기 상태를 저장해야 고객 세션과 변호사 세션이 같은 사건을 이어받을 수 있다.
    (서버를 재시작해도 '변호사 검토 대기' 사건이 사라지지 않음) 테스트는 AGENT_CHECKPOINT=memory."""
    from . import config

    if config.CHECKPOINT == "sqlite":
        try:
            import sqlite3

            from langgraph.checkpoint.sqlite import SqliteSaver

            config.CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
            return SqliteSaver(sqlite3.connect(str(config.CHECKPOINT_PATH), check_same_thread=False))
        except ImportError:
            pass
    return InMemorySaver()


@lru_cache(maxsize=1)
def get_graph():
    return build_graph(_default_checkpointer())


def mermaid() -> str:
    return get_graph().get_graph().draw_mermaid()
