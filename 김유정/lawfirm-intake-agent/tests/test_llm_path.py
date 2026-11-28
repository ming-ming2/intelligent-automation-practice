"""LLM 경로 검증: 실제 API 대신 노드별로 그럴듯한 JSON 을 돌려주는 가짜 LLM 을 주입해
LLM 모드의 파싱·검증 로직(특히 존재하지 않는 판례 id 제거)이 동작하는지 확인한다.

    python -m tests.test_llm_path
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import os  # noqa: E402
os.environ.setdefault("AGENT_CHECKPOINT", "memory")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import graph as graph_mod, llm as llm_mod  # noqa: E402
from app.runner import path_of, run_to_end  # noqa: E402


class _Msg:
    def __init__(self, c):
        self.content = c


class FakeLLM:
    def invoke(self, messages):
        sys_p, user = messages[0].content, messages[1].content
        if "사전상담 접수 담당" in sys_p:
            return _Msg(json.dumps({"field": "labor", "field_confidence": 0.95,
                                    "summary": "30인 규모 회사에서 3년 근무 후 카카오톡으로 해고 통보를 받음.",
                                    "facts": {"event_date": "2026-10-30", "company_size": 30, "employment_period": "3년"},
                                    "opposing_parties": [], "internal_info_request": False, "safety_risk": False},
                                   ensure_ascii=False))
        if "법률 검색 전문가" in sys_p:
            return _Msg('```json\n{"query": "부당해고 해고 서면통지 카카오톡", "terms": ["부당해고", "해고통지", "서면통지", "해고"]}\n```')
        if "리서치 검수자" in sys_p:
            ids = re.findall(r"- ((?:P|S)-[A-Z]{3}-[\w-]+) \|", user)
            keep = [i for i in ids if i in ("P-LAB-04", "P-LAB-05", "P-LAB-06", "P-LAB-07", "S-LAB-27", "S-LAB-28")]
            return _Msg(json.dumps({"relevant_ids": keep, "reason": "서면통지 쟁점"}))
        if "시니어 어쏘" in sys_p:
            return _Msg(json.dumps({
                "issues": [{"issue": "서면통지 흠결", "analysis": "카카오톡 통보만으로는 제27조 요건 충족이 어렵다.", "polarity": "fav"}],
                "applicable_law": [{"doc_id": "S-LAB-27", "reason": "서면통지 의무"}],
                "similar_cases": [{"doc_id": "P-LAB-05", "how_it_applies": "사유의 구체성"},
                                  {"doc_id": "P-FAKE-99", "how_it_applies": "LLM 이 지어낸 판례"}],
                "internal_insights": [{"memo_id": "M-LAB-01", "insight": "서면통지 흠결 1순위"}],
                "preliminary_view": "절차상 하자를 다툴 여지가 있다.", "recommended_actions": ["구제신청 기한 확인"],
                "confidence": 0.7}, ensure_ascii=False))
        if "AI 사전상담원" in sys_p:
            return _Msg("카카오톡 해고 통보는 근로기준법 제27조의 서면통지 요건을 충족하지 못할 수 있습니다(대법원 2011다42324). "
                        "부당해고 구제신청은 해고일부터 3개월 이내에 해야 합니다.")
        raise RuntimeError("unknown prompt")


def main() -> int:
    llm_mod.set_llm(FakeLLM())
    graph_mod.get_graph.cache_clear()
    try:
        s = run_to_end("회사에서 3년 일했는데 10월 30일 사장이 카톡으로 내일부터 나오지 말라고 했어요. 직원은 30명 정도입니다.",
                       on_ask=lambda p: "", on_review=lambda p: {"decision": "approve"}, reference_date="2026-11-28")
    finally:
        llm_mod.set_llm(None)
        graph_mod.get_graph.cache_clear()
    modes = {t["node"]: t["mode"] for t in s["trace"]}
    dropped = next(t["dropped_invalid_ids"] for t in s["trace"] if t["node"] == "analyze")
    checks = {
        "intake LLM 모드": modes.get("intake") == "llm",
        "analyze LLM 모드": modes.get("analyze") == "llm",
        "compose LLM 모드": modes.get("compose") == "llm",
        "지어낸 판례 id 제거": dropped == ["P-FAKE-99"],
        "정상 종료": s["final_status"] == "answered",
    }
    print(" → ".join(path_of(s)))
    for k, v in checks.items():
        print(f"{'PASS' if v else 'FAIL'}  {k}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
