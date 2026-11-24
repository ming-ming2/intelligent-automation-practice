"""공식 문서 5종의 범위에서 문의 유형별 필수 근거 항목을 정의한다.

LLM은 항목별 근거를 고른다. 시스템은 모든 필수 항목에 근거가 있는지 판정한다.
초기 TC-01에서는 수집 문서의 범위를 벗어난 근거를 요구해 재검색 한도에 도달했다.
"""

from typing import NamedTuple


class EvidenceTopic(NamedTuple):
    name: str
    query: str | None  # 설정된 고정 검색어는 분류 단계에서 생성한 검색어와 함께 첫 검색에 사용한다.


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
    "MISSING_ADULT": (
        EvidenceTopic("가출인 신고 접수 절차", "가출인 신고 접수 관할 관계없이 제15조"),
        EvidenceTopic("경찰의 가출인 발견·수색 절차", "가출인 신고에 대한 조치 제16조 현장 탐문 수색"),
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
