from typing import Any

from app import llm
from app.agent.evidence_topics import topic_queries
from app.agent.state import SafeFindState
from app.agent.trace import step
from app.schemas.case import CaseAnalysis

# 발견 아동은 공개 실종정보와 신원을 대조하지 않도록 코드에서 조회 대상에서 제외한다(PRD 3.3).
# 일반 성인 가출인은 공개 API 명세의 요청 대상(010·060·070)에 없어 지침 검색으로 안내한다.
NO_PUBLIC_LOOKUP = {"FOUND_CHILD", "MISSING_ADULT"}

CLASSIFY_INSTRUCTIONS = """\
너는 경찰청 실종 관련 문의를 정리하는 보조 담당자다. 문의를 읽고 다음을 판단한다.

case_type
- FOUND_CHILD: 보호자가 확인되지 않은 아동을 발견했거나 보호 중이다.
- MISSING_CHILD: 18세 미만 아동이 실종되었다.
- MISSING_ELDERLY: 치매환자 등 고령자가 실종되었다.
- MISSING_ADULT: 일반 성인의 가출·실종 또는 귀가하지 않고 연락이 끊긴 상황이다.
  "집나간 영식이형좀 찾아주세요", "형이 안 돌아와요 찾아주세요" 같은 문의도 포함한다.
  아동·고령자 실종으로 확인되는 내용은 해당 유형을 우선한다.
- SIGHTING_REPORT: 실종자로 보이는 사람을 목격했다는 제보다.
- GENERAL_INQUIRY: 실종 신고 절차, 제도, 공개 실종경보 등에 관한 일반 문의다.
- OTHER: 실종과 관련이 없다.
  성인이라는 이유나 시각·장소 정보가 부족하다는 이유로 OTHER로 분류하지 않는다.

facts: 원문에 적힌 내용만 옮긴다. 적혀 있지 않은 항목은 null로 둔다. 추측하지 않는다.

public_lookup
- ALERT: 공개 실종경보를 확인해야 하는 문의다.
- SEARCH: 공개 실종자 검색이 필요한 문의다(목격 제보 등).
- NONE: 공개 API 조회가 필요 없다.
  일반 성인 가출·실종(MISSING_ADULT)은 NONE으로 둔다. 공식 지침 검색은 계속 수행한다.

search_queries: 문의 상황을 공식 문서에서 찾을 검색어 2개를 만든다.
법령 용어(실종아동등, 보호자, 신고 등)와 시민 안내에 쓰이는 일상 표현을 함께 쓴다.
"""


def classify_case(state: SafeFindState) -> dict[str, Any]:
    analysis = llm.ask(CaseAnalysis, CLASSIFY_INSTRUCTIONS, state["input_text"])
    case_type = analysis.case_type
    public_lookup = "NONE" if case_type in NO_PUBLIC_LOOKUP else analysis.public_lookup
    return {
        "case_type": case_type,
        "case_summary": analysis.summary,
        "case_facts": analysis.facts.model_dump(),
        "public_lookup": public_lookup,
        "search_queries": [*analysis.search_queries, *topic_queries(case_type)],
        **step("classify_case", f"{case_type}로 분류, 공개 API 조회: {public_lookup}"),
    }
