"""문의 유형별 법적 구분과 신고자 역할.

업무처리 규칙 제2조의 구분을 근거 판단, 보고서 작성, 근거 검증에 제공한다.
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
    "MISSING_ADULT": CaseProfile(
        "일반 성인의 가출·실종 문의다. 18세 이상이며 실종아동등에 해당하지 않는 경우 "
        "가출인 신고 절차를 검토한다. 원문에 없는 나이·치매·장애 여부를 단정하지 않는다",
        "실종자를 찾는 신고자. 가족·지인일 수 있으며 보호자 여부는 원문에서 확인한다",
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

# 시나리오에서 확인된 적용 대상 혼동을 근거 판단·작성·검증 지시문에 예시로 제공한다(TEST_PLAN 실패 사례 2, 3).
MISAPPLICATION_EXAMPLES = (
    "찾는실종아동등의 절차를 보호실종아동등이나 목격 제보 사안에 쓰는 것, "
    "가출인 조항을 실종아동등 사안에 쓰는 것, "
    "발견자 행동요령을 보호자의 실종 신고 사안에 쓰는 것, "
    "신고자가 보호자인지 확인하는 절차를 목격자·발견자의 신고에 쓰는 것"
)


def profile_for(case_type: str) -> CaseProfile | None:
    return CASE_PROFILES.get(case_type)
