"""LangGraph State 정의."""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict, total=False):
    # ---- 입력
    client_input: str                 # 고객 최초 상담 내용
    reference_date: str               # 기한 계산 기준일(ISO). 테스트 재현성을 위해 주입 가능
    clarifications: list[dict]        # 추가 질문/답변 기록 [{"questions": [...], "answer": "..."}]
    full_text: str                    # 최초 입력 + 추가 답변 전체

    # ---- 접수·분류 (intake)
    field: str                        # labor, lease, family, inheritance, criminal, traffic, contract, ...
    field_label: str
    field_confidence: float
    summary: str
    facts: dict[str, Any]             # 분야별 체크리스트 기준 사실관계
    parties: list[str]                # 상대방(회사·개인)
    internal_info_request: bool       # 고객이 로펌 내부정보를 요구했는지
    safety_risk: bool

    # ---- 이해충돌
    conflict: dict

    # ---- 정보 충분성
    missing_info: list[str]
    questions: list[str]
    info_round: int

    # ---- RAG
    search_terms: list[str]
    search_query: str
    retrieval_round: int
    retrieved: list[dict]             # public 문서(판례·법령·FAQ)
    internal_refs: list[dict]         # internal 문서(사건 메모) - 변호사 브리프 전용
    retrieval_quality: float
    low_evidence: bool

    # ---- 분석·위험도
    analysis: dict
    deadlines: list[dict]
    risk: dict
    needs_human: bool
    assigned_lawyer: dict
    human_review: dict

    # ---- 결과
    client_response: str
    lawyer_brief: str
    guard: dict
    guard_retries: int
    final_status: str

    # ---- 실행 경로 기록(노드별로 누적)
    trace: Annotated[list[dict], operator.add]
