"""LangGraph with injected model/retrieval services for deterministic tests."""
from dataclasses import dataclass
from typing import Callable
from app.agent import routing as r
from app.agent.state import SupportState
from app.agent.nodes import analysis as a, evidence as e, report as p

@dataclass
class Services:
    ask: Callable
    search: Callable


def live_services():
    from app.llm import ask
    from app.rag.retriever import get_retriever
    return Services(ask, lambda query, **kw: get_retriever().search(query, **kw))


def build_graph(checkpointer=None, services=None):
    from langgraph.graph import StateGraph, START, END
    from langgraph.checkpoint.memory import InMemorySaver
    svc = services or live_services()
    b = StateGraph(SupportState)
    dependent = [a.classify_case, a.refine_search, a.diagnose_again, e.retrieve_guidance, e.evaluate_evidence,
                 p.create_draft, p.validate_report, p.rewrite_draft, p.revise_report]
    for fn in dependent:
        def bind(func):
            def node(state):
                return func(state, svc)
            return node
        b.add_node(fn.__name__, bind(fn))
    for fn in [a.request_more_info,p.human_review,p.confirm_resolution,p.finalize_report,p.finalize_duplicate,p.escalate_case,p.hold_case]:
        b.add_node(fn.__name__,fn)
    b.add_edge(START,'classify_case')
    b.add_conditional_edges('classify_case',r.after_classify,{'ask':'request_more_info','search':'retrieve_guidance','escalate':'escalate_case'})
    b.add_conditional_edges('request_more_info',r.after_answer,{'classify':'classify_case','hold':'hold_case'})
    b.add_edge('retrieve_guidance','evaluate_evidence')
    b.add_conditional_edges('evaluate_evidence',r.after_evidence,{'draft':'create_draft','refine':'refine_search','ask':'request_more_info','escalate':'escalate_case'})
    b.add_conditional_edges('refine_search',r.after_search_refine,{'search':'retrieve_guidance','ask':'request_more_info','escalate':'escalate_case'})
    b.add_edge('create_draft','validate_report')
    b.add_conditional_edges('validate_report',r.after_validation,{'review':'human_review','rewrite':'rewrite_draft','escalate':'escalate_case'})
    b.add_edge('rewrite_draft','validate_report')
    b.add_conditional_edges('human_review',r.after_review,{'confirm':'confirm_resolution','duplicate':'finalize_duplicate','revise':'revise_report','hold':'hold_case','escalate':'escalate_case'})
    b.add_edge('revise_report','validate_report')
    b.add_conditional_edges('confirm_resolution',r.after_confirmation,{'finalize':'finalize_report','diagnose':'diagnose_again','escalate':'escalate_case'})
    b.add_conditional_edges('diagnose_again',r.after_refine,{'search':'retrieve_guidance','escalate':'escalate_case'})
    for name in ['finalize_report','finalize_duplicate','escalate_case','hold_case']:
        b.add_edge(name,END)
    return b.compile(checkpointer=checkpointer if checkpointer is not None else InMemorySaver())
