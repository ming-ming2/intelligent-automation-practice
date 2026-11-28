"""Adapted from SafeFindState: separate retries, shared state, additive trace."""
import operator
from typing import Annotated, TypedDict, Any

class SupportState(TypedDict, total=False):
    output_language: str
    case_id: str
    input_text: str
    source_issue: int | None
    classification: dict
    clarification_answers: list[str]
    clarification_count: int
    search_queries: list[str]
    used_search_queries: list[str]
    retrieved_docs: list[dict]
    evidence_assessment: dict
    evidence_sufficient: bool
    retry_count: int
    draft_report: dict | None
    validation_result: dict
    rewrite_count: int
    review_status: str
    review_feedback: str
    revision_count: int
    resolution_feedback: str
    diagnostic_count: int
    failed_attempts: list[dict]
    index_snapshot: str
    execution_status: str
    hold_reason: str
    final_report: dict | None
    search_mode: str
    trace: Annotated[list[dict[str, Any]], operator.add]


def initial_state(text, case_id, source_issue=None, mode='hybrid', output_language='auto'):
    from app.privacy import redact
    if output_language not in ('auto', 'ko'):
        raise ValueError('Unsupported output language')
    return {**({'output_language': output_language} if output_language != 'auto' else {}), 'case_id': case_id, 'input_text': redact(text), 'source_issue': source_issue,
            'clarification_answers': [], 'clarification_count': 0, 'search_queries': [], 'used_search_queries': [],
            'retrieved_docs': [], 'evidence_sufficient': False, 'retry_count': 0,
            'draft_report': None, 'validation_result': {}, 'rewrite_count': 0, 'review_status': 'NOT_STARTED',
            'review_feedback': '', 'revision_count': 0, 'resolution_feedback': '', 'diagnostic_count': 0, 'failed_attempts': [],
            'execution_status': 'RUNNING', 'hold_reason': '', 'final_report': None, 'search_mode': mode, 'trace': []}
