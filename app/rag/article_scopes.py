"""업무처리 규칙 조문별 적용 대상.

지시문을 보완한 뒤에도 잘못 적용된 조문은 코드로 제한한다(TEST_PLAN 실패 사례 4).
발췌문에 조문이 여러 개 있으면 모든 조문이 해당 유형에서 제외될 때만 발췌문을 제외한다.
"""

import re
from typing import Any

ARTICLE_NUMBER = re.compile(r"제\s*\d+\s*조(?:의\s*\d+)?")

MISSING_REPORT_TYPES = frozenset({"MISSING_CHILD", "MISSING_ELDERLY", "GENERAL_INQUIRY"})
NON_CHILD_TYPES = frozenset({"MISSING_ELDERLY", "MISSING_ADULT", "SIGHTING_REPORT", "GENERAL_INQUIRY"})

ARTICLE_SCOPES: dict[tuple[str, str], frozenset[str]] = {
    # 보호자가 신고한 찾는실종아동등 사건에 출동한 경찰관의 절차다.
    ("RULE-MISSING-PERSON-AFFAIRS", "제14조"): MISSING_REPORT_TYPES,
    # 제15조와 제16조는 가출인(18세 이상) 신고의 접수와 조치를 다룬다.
    ("RULE-MISSING-PERSON-AFFAIRS", "제15조"): NON_CHILD_TYPES,
    ("RULE-MISSING-PERSON-AFFAIRS", "제16조"): NON_CHILD_TYPES,
}


def articles_in(doc: dict[str, Any]) -> list[str]:
    return [re.sub(r"\s+", "", number) for number in ARTICLE_NUMBER.findall(doc["section"])]


def applies_to(doc: dict[str, Any], case_type: str) -> bool:
    scopes = [ARTICLE_SCOPES.get((doc["document_id"], article)) for article in articles_in(doc)]
    return not scopes or any(scope is None or case_type in scope for scope in scopes)
