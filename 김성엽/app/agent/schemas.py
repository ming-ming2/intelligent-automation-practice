from typing import Literal
from pydantic import BaseModel, Field

class Classification(BaseModel):
    category: Literal['bug', 'usage', 'environment', 'feature_request', 'unknown', 'out_of_scope']
    symptom: str
    streamlit_version: str
    environment: str
    reproduction: str
    error_text: str
    search_ready: bool = Field(description="Observed facts contain a concrete symptom, API, error or task suitable for meaningful retrieval; not a claim of diagnostic certainty.")
    questions: list[str] = Field(max_length=3)
    queries: list[str] = Field(max_length=4)

class QueryPlan(BaseModel):
    queries: list[str] = Field(max_length=4)

class TopicEvidence(BaseModel):
    topic: str
    chunk_ids: list[str]

class EvidenceJudgment(BaseModel):
    disposition: Literal['guide', 'duplicate_candidate', 'escalate']
    reason: str
    topics: list[TopicEvidence]
    duplicate_compatible: bool = Field(default=False, description='A prior issue has matching observed trigger/reproduction conditions, not only a shared API or error string.')
    alternative_guide_topics: list[TopicEvidence] = Field(default_factory=list, description='Evidence for a safe applicable guide, even when another action was selected; empty when unavailable.')
    material_questions: list[str] = Field(default_factory=list, max_length=3, description='Only facts the user must supply before a safe guide or credible duplicate assessment is possible.')

class Claim(BaseModel):
    topic: str
    text: str
    chunk_ids: list[str] = Field(min_length=1)

class Draft(BaseModel):
    summary: str
    claims: list[Claim] = Field(min_length=1, max_length=12)
    limitations: list[str]
    next_action: Literal['guide', 'duplicate_candidate', 'escalate']

class ClaimCheck(BaseModel):
    index: int
    supported: bool
    applicable: bool
    safe_to_suggest: bool
    reason: str

class ReportJudgment(BaseModel):
    checks: list[ClaimCheck]
    case_facts_consistent: bool
    limitations_adequate: bool
    reason: str
