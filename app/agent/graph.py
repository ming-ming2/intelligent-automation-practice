"""SafeFind LangGraph.

설계 문서 3장의 업무 흐름을 따르되, 3.2의 보완 사항에 따라 다음을 바꿨다.
- 긴급 판단(check_urgency)을 분류보다 먼저 둔다. 규칙으로 놓친 긴급 유형은 분류 뒤에 안내한다.
- 「안내 후 분석 진행 가능?」은 분류 결과가 OTHER인지로 판단하고, 종료 사유는 hold_case가 남긴다.
- 수정한 보고서(revise_report)는 다시 근거 검증을 거친 뒤 담당자에게 간다.
- 근거 검증에 실패하면 재검색하지 않고 지적 사항대로 초안을 다시 쓴다(rewrite_draft).
  근거가 충분하다고 판정된 뒤의 실패라 문장의 문제이고, 재검색과 횟수를 따로 센다.
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agent import routing
from app.agent.nodes.classify import classify_case
from app.agent.nodes.evaluate import evaluate_evidence
from app.agent.nodes.hold import hold_case
from app.agent.nodes.police_lookup import lookup_police_api
from app.agent.nodes.report import create_draft, finalize_report, revise_report, rewrite_draft
from app.agent.nodes.required_info import check_required_info, request_more_info
from app.agent.nodes.retrieve import refine_search, retrieve_guidance
from app.agent.nodes.review import human_review
from app.agent.nodes.urgency import check_urgency, show_emergency_guidance
from app.agent.nodes.validate import validate_report
from app.agent.state import SafeFindState

NODES = (
    check_urgency,
    show_emergency_guidance,
    classify_case,
    check_required_info,
    request_more_info,
    lookup_police_api,
    retrieve_guidance,
    evaluate_evidence,
    refine_search,
    create_draft,
    validate_report,
    rewrite_draft,
    human_review,
    revise_report,
    finalize_report,
    hold_case,
)


def build_graph(checkpointer: BaseCheckpointSaver | None = None) -> CompiledStateGraph:
    builder = StateGraph(SafeFindState)
    for node in NODES:
        builder.add_node(node)

    builder.add_edge(START, "check_urgency")
    builder.add_conditional_edges(
        "check_urgency",
        routing.route_urgency,
        {"emergency": "show_emergency_guidance", "normal": "classify_case"},
    )
    builder.add_conditional_edges(
        "show_emergency_guidance",
        routing.route_after_emergency,
        {"classify": "classify_case", "check_info": "check_required_info"},
    )
    builder.add_conditional_edges(
        "classify_case",
        routing.route_after_classify,
        {"emergency": "show_emergency_guidance", "check_info": "check_required_info", "hold": "hold_case"},
    )
    builder.add_conditional_edges(
        "check_required_info",
        routing.route_required_info,
        {"ask": "request_more_info", "lookup": "lookup_police_api", "hold": "hold_case"},
    )
    builder.add_conditional_edges(
        "request_more_info",
        routing.route_after_answer,
        {"recheck": "check_required_info", "hold": "hold_case"},
    )
    builder.add_edge("lookup_police_api", "retrieve_guidance")
    builder.add_edge("retrieve_guidance", "evaluate_evidence")
    builder.add_conditional_edges(
        "evaluate_evidence",
        routing.route_evidence,
        {"draft": "create_draft", "retry": "refine_search", "hold": "hold_case"},
    )
    builder.add_conditional_edges(
        "refine_search",
        routing.route_refined_search,
        {"search": "retrieve_guidance", "hold": "hold_case"},
    )
    builder.add_edge("create_draft", "validate_report")
    builder.add_conditional_edges(
        "validate_report",
        routing.route_validation,
        {"review": "human_review", "rewrite": "rewrite_draft", "hold": "hold_case"},
    )
    builder.add_edge("rewrite_draft", "validate_report")
    builder.add_conditional_edges(
        "human_review",
        routing.route_review,
        {"approve": "finalize_report", "revise": "revise_report", "hold": "hold_case"},
    )
    builder.add_edge("revise_report", "validate_report")
    builder.add_edge("finalize_report", END)
    builder.add_edge("hold_case", END)

    return builder.compile(checkpointer=checkpointer or InMemorySaver())
