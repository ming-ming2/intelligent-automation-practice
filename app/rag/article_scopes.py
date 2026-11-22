"""조문별 적용 대상 유형.

법적 구분과 신고자 역할을 LLM 입력과 지시문으로 알려 줘도 계속 잘못 적용된 조문은
규칙으로 막는다(TEST_PLAN 실패 사례 4). 표에 없는 조문은 모든 유형에 적용될 수 있다고 본다.
한 조각에 여러 조문이 묶여 있으면, 모든 조문이 이 유형에 적용되지 않을 때만 조각을 제외한다.
"""

import re
from typing import Any

ARTICLE_NUMBER = re.compile(r"제\s*\d+\s*조(?:의\s*\d+)?")

MISSING_REPORT_TYPES = frozenset({"MISSING_CHILD", "MISSING_ELDERLY", "GENERAL_INQUIRY"})
NON_CHILD_TYPES = frozenset({"MISSING_ELDERLY", "SIGHTING_REPORT", "GENERAL_INQUIRY"})

ARTICLE_SCOPES: dict[tuple[str, str], frozenset[str]] = {
    # 보호자의 찾는실종아동등 신고를 받고 출동한 경찰관의 절차. 발견 아동·목격 제보 사안에 네 번 잘못 적용되었다.
    ("RULE-MISSING-PERSON-AFFAIRS", "제14조"): MISSING_REPORT_TYPES,
    # 가출인(18세 이상) 신고 접수와 조치. 아동 유형에는 적용되지 않는다.
    ("RULE-MISSING-PERSON-AFFAIRS", "제15조"): NON_CHILD_TYPES,
    ("RULE-MISSING-PERSON-AFFAIRS", "제16조"): NON_CHILD_TYPES,
}


def articles_in(doc: dict[str, Any]) -> list[str]:
    return [re.sub(r"\s+", "", number) for number in ARTICLE_NUMBER.findall(doc["section"])]


def applies_to(doc: dict[str, Any], case_type: str) -> bool:
    scopes = [ARTICLE_SCOPES.get((doc["document_id"], article)) for article in articles_in(doc)]
    return not scopes or any(scope is None or case_type in scope for scope in scopes)
