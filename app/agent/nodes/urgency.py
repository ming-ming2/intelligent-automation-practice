"""긴급 여부 판단과 공식 신고 채널 안내.

설계 문서 3.2에 따라 긴급 판단은 LLM을 부르지 않는 규칙 검사로 하고,
분류(classify_case)보다 먼저 실행한다. LLM 분류는 규칙이 놓친 긴급 유형을
나중에 잡는 보조 수단이다(routing.route_after_classify).
"""

import re
from typing import Any, NamedTuple

from app.agent.state import SafeFindState
from app.agent.trace import step

EMERGENCY_NOTICE = (
    "즉시 112에 신고하십시오. 18세 미만 아동, 치매환자, 지적·자폐성·정신장애인의 실종은 "
    "경찰청 실종아동찾기센터(국번 없이 182)에서도 24시간 신고·상담을 받습니다."
)


class UrgentSignal(NamedTuple):
    name: str
    subject: str
    situation: str | None


URGENT_SIGNALS = (
    UrgentSignal(
        "보호자가 확인되지 않은 아동",
        r"아이|아동|어린이|아기|애기|꼬마|유아",
        r"발견|혼자|울고|보호자|보호하고|보호 중|길을 잃|미아",
    ),
    UrgentSignal(
        "아동 실종",
        r"아이|아들|딸|자녀|아동|어린이",
        r"없어졌|사라졌|실종|안 보|돌아오지|연락이 (안|되지 않|없)|찾을 수 없|잃어버",
    ),
    UrgentSignal(
        "치매환자·장애인 실종",
        r"치매|지적장애|자폐|발달장애|정신장애",
        r"실종|나가|나간|돌아오지|연락|없어졌|사라졌|찾",
    ),
    UrgentSignal(
        "즉각적 위험",
        r"납치|유괴|끌려|흉기|위협|다쳤|피를|쓰러|의식이 없|물에 빠",
        None,
    ),
)


def detect_urgent_signals(text: str) -> list[str]:
    return [
        signal.name
        for signal in URGENT_SIGNALS
        if re.search(signal.subject, text)
        and (signal.situation is None or re.search(signal.situation, text))
    ]


def check_urgency(state: SafeFindState) -> dict[str, Any]:
    signals = detect_urgent_signals(state["input_text"])
    summary = f"긴급 신호 감지: {', '.join(signals)}" if signals else "긴급 신호 없음"
    return {"is_urgent": bool(signals), **step("check_urgency", summary)}


def show_emergency_guidance(state: SafeFindState) -> dict[str, Any]:
    trigger = "규칙 기반 긴급 신호" if state["is_urgent"] else f"문의 유형 {state['case_type']}"
    return {
        "is_urgent": True,
        "emergency_notice": EMERGENCY_NOTICE,
        "user_notice": EMERGENCY_NOTICE,
        **step("show_emergency_guidance", f"신고 채널 안내({trigger})"),
    }
