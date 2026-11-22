"""문의 유형별 법적 구분과 신고자 역할.

업무처리 규칙은 찾는실종아동등, 보호실종아동등, 가출인에 따라 절차를 달리 정한다(규칙 제2조).
이 구분 없이 주제만 보고 문서 조각을 고르면, 적용 대상이 다른 조문을 대응 안내로 쓴다
(TEST_PLAN 실패 사례 2). 근거 판단, 초안 작성, 근거 검증이 모두 이 구분을 받는다.
"""

from typing import NamedTuple


class CaseProfile(NamedTuple):
    legal_status: str
    reporter: str


CASE_PROFILES: dict[str, CaseProfile] = {
    "FOUND_CHILD": CaseProfile(
        "보호자가 확인되지 않은 아동등이다. 경찰관이 보호하면 보호실종아동등"
        "(보호자가 확인되지 않아 경찰관이 보호하고 있는 실종아동등)에 해당한다. 찾는실종아동등이 아니다",
        "발견자. 아동을 발견해 보호 중인 사람이며 보호자가 아니다",
    ),
    "MISSING_CHILD": CaseProfile(
        "찾는실종아동등(보호자가 찾고 있는 실종아동등)이다",
        "보호자",
    ),
    "MISSING_ELDERLY": CaseProfile(
        "치매환자이면 찾는실종아동등(보호자가 찾고 있는 실종아동등)이다. "
        "치매가 확인되지 않은 18세 이상의 사람이면 가출인이다",
        "보호자",
    ),
    "SIGHTING_REPORT": CaseProfile(
        "이미 실종된 찾는실종아동등 또는 가출인에 대한 목격 정보다",
        "목격자. 실종자의 보호자가 아니다",
    ),
    "GENERAL_INQUIRY": CaseProfile(
        "특정 사건이 아닌 제도·절차에 관한 일반 문의다",
        "일반 문의자",
    ),
}

# 시나리오 실행에서 실제로 나온 혼동(TEST_PLAN 실패 사례 2, 3). 근거 판단·초안·검증 지시문이 함께 쓴다.
MISAPPLICATION_EXAMPLES = (
    "찾는실종아동등의 절차를 보호실종아동등이나 목격 제보 사안에 쓰는 것, "
    "가출인 조항을 실종아동등 사안에 쓰는 것, "
    "발견자 행동요령을 보호자의 실종 신고 사안에 쓰는 것, "
    "신고자가 보호자인지 확인하는 절차를 목격자·발견자의 신고에 쓰는 것"
)


def profile_for(case_type: str) -> CaseProfile | None:
    return CASE_PROFILES.get(case_type)
