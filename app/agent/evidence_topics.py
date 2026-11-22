"""유형별 필수 근거 항목.

근거가 충분한지는 LLM에게 묻지 않고, 이 항목이 모두 채워졌는지로 판단한다.
LLM은 어느 문서 조각이 어느 항목에 해당하는지만 고른다. 「충분한가」를 열어 두고
물었더니 수집한 문서에 없는 내용까지 요구하며 재검색을 소진했다(TC-01 첫 실행).

항목은 수집한 공식 문서 5종이 다루는 범위 안에서 정한다.
"""

from typing import NamedTuple


class EvidenceTopic(NamedTuple):
    name: str
    query: str | None  # 첫 검색에 함께 넣는 고정 검색어. None이면 분류 단계의 검색어만 쓴다.


EVIDENCE_TOPICS: dict[str, tuple[EvidenceTopic, ...]] = {
    "FOUND_CHILD": (
        EvidenceTopic("신고 채널", "길 잃은 아이를 발견했을 때 182 112 신고"),
        EvidenceTopic("발견한 아동의 보호 방법", "보호자를 잃은 아이를 발견했을 때 대처법"),
        EvidenceTopic("경찰의 발견 아동 처리 절차", "보호실종아동등 발견 신고 접수 경찰 조치 인계"),
    ),
    "MISSING_CHILD": (
        EvidenceTopic("신고 채널", "아이가 실종되었을 때 182 112 신고"),
        EvidenceTopic("경찰의 실종 신고 처리 절차", "찾는실종아동등 신고 접수 초동조치 수색"),
    ),
    "MISSING_ELDERLY": (
        EvidenceTopic("신고 채널", "치매환자가 실종되었을 때 182 112 신고"),
        EvidenceTopic("경찰의 실종 신고 처리 절차", "치매환자 실종아동등 신고 접수 초동조치 수색"),
    ),
    "SIGHTING_REPORT": (
        EvidenceTopic("제보 채널", "실종자를 목격했을 때 182 112 신고 제보"),
        EvidenceTopic("경찰의 실종자 발견·수색 절차", "실종아동등 발견 수색 수사 경찰 조치"),
    ),
    "GENERAL_INQUIRY": (EvidenceTopic("문의한 제도·절차에 대한 공식 설명", None),),
}


def topics_for(case_type: str) -> tuple[EvidenceTopic, ...]:
    return EVIDENCE_TOPICS.get(case_type, ())


def topic_queries(case_type: str) -> list[str]:
    return [topic.query for topic in topics_for(case_type) if topic.query]
