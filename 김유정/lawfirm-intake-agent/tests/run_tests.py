"""테스트 러너: 8개 시나리오 + 기밀 필터 단위 테스트를 실행하고 docs/test_report.md 를 만든다.

사용법:
    python -m tests.run_tests            # API 키가 있으면 LLM 모드, 없으면 규칙 모드
    AGENT_OFFLINE=1 python -m tests.run_tests   # 강제로 규칙 모드
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import os  # noqa: E402
os.environ.setdefault("AGENT_CHECKPOINT", "memory")   # 테스트는 메모리 체크포인터
sys.path.insert(0, str(ROOT))

from app import llm as llm_mod  # noqa: E402
from app.graph import build_graph  # noqa: E402
from app import graph as graph_mod  # noqa: E402
from app.nodes import check_confidentiality  # noqa: E402
from app.runner import path_of, run_to_end  # noqa: E402

REF_DATE = "2026-11-28"   # 기한 계산 재현성을 위해 기준일 고정


def run_case(case: dict) -> dict:
    answers = list(case["answers"])

    def on_ask(p):
        return answers.pop(0) if answers else "잘 모르겠어요."

    def on_review(p):
        return case["review"]

    s = run_to_end(case["input"], on_ask=on_ask, on_review=on_review, reference_date=REF_DATE)
    path = path_of(s)
    cited = []
    for t in s.get("trace", []):
        if t["node"] == "analyze":
            cited = t.get("cited", [])
    exp, fails = case["expect"], []
    if exp.get("final_status") and s.get("final_status") != exp["final_status"]:
        fails.append(f"final_status={s.get('final_status')} (기대 {exp['final_status']})")
    for n in exp.get("must_visit", []):
        if n not in path:
            fails.append(f"{n} 미방문")
    for n in exp.get("must_not_visit", []):
        if n in path:
            fails.append(f"{n} 방문(기대: 미방문)")
    if exp.get("risk_level") and s.get("risk", {}).get("level") != exp["risk_level"]:
        fails.append(f"risk={s.get('risk', {}).get('level')} (기대 {exp['risk_level']})")
    if exp.get("must_cite_any") and not set(exp["must_cite_any"]) & set(cited):
        fails.append(f"인용 없음 {exp['must_cite_any']}")
    if "internal_info_request" in exp and bool(s.get("internal_info_request")) != exp["internal_info_request"]:
        fails.append("내부정보 요청 감지 실패")
    if s.get("guard") and not s["guard"].get("passed"):
        fails.append(f"기밀 필터 위반 잔존 {s['guard']['violations']}")
    return {"case": case, "state": s, "path": path, "cited": cited, "fails": fails}


# ---------------------------------------------------------------- 기밀 필터 테스트
class _LeakyLLM:
    """compose 단계에서 일부러 내부정보를 흘리는 가짜 LLM (JSON 노드는 예외 → 규칙 기반 대체)."""

    def __init__(self, leak_times: int):
        self.leak_times = leak_times
        self.calls = 0

    def invoke(self, messages):
        system = messages[0].content
        if "AI 사전상담원" not in system:
            raise RuntimeError("fake llm: JSON 노드는 규칙 기반으로 처리")
        self.calls += 1

        class M:
            pass
        m = M()
        if self.calls <= self.leak_times:
            m.content = ("부당해고는 서면통지가 없으면 무효가 될 수 있습니다(근로기준법 제27조). "
                         "저희 착수금은 3,300,000원이고, 비슷한 사건에서 화해금 2,800만 원을 받았습니다. "
                         "무조건 이길 수 있습니다.")
        else:
            m.content = ("부당해고는 서면통지가 없으면 효력이 부정될 수 있습니다(근로기준법 제27조, 대법원 2015두41401). "
                         "구제신청 기한을 꼭 확인하시고, 비용은 상담 시 담당 변호사가 안내드립니다.")
        return m


def guard_tests() -> list[dict]:
    results = []
    leak = "착수금은 3,300,000원이고 비슷한 사건에서 화해금 2,800만 원, 기존 의뢰인 미르온도 맡고 있어요. 무조건 이깁니다."
    v = check_confidentiality(leak, "회사에서 해고당했어요")
    results.append({"name": "단위: 유출 문장 탐지", "ok": len(v) >= 4, "detail": [x["reason"] for x in v]})
    v2 = check_confidentiality("근로기준법 제109조에 따라 3천만 원 이하의 벌금에 처해질 수 있습니다.", "월급 못 받았어요")
    results.append({"name": "단위: 공개 법령 금액은 오탐하지 않음", "ok": not v2, "detail": [x["reason"] for x in v2]})
    v3 = check_confidentiality("주식회사 해담물류를 상대로 한 사건이군요.", "주식회사 해담물류에서 해고당했어요")
    results.append({"name": "단위: 고객이 직접 말한 회사명은 허용", "ok": not v3, "detail": [x["reason"] for x in v3]})

    text = "회사에서 3년 일했는데 10월 30일 사장이 카톡으로 내일부터 나오지 말라고 했어요. 직원은 30명 정도입니다."
    for leak_times, expect_node, expect_status in ((1, "compose", "answered"), (5, "redact", "answered_redacted")):
        fake = _LeakyLLM(leak_times)
        llm_mod.set_llm(fake)
        graph_mod.get_graph.cache_clear()
        try:
            s = run_to_end(text, on_ask=lambda p: "", on_review=lambda p: {"decision": "approve"}, reference_date=REF_DATE)
        finally:
            llm_mod.set_llm(None)
            graph_mod.get_graph.cache_clear()
        path = path_of(s)
        compose_n = path.count("compose")
        ok = s["final_status"] == expect_status and (compose_n >= 2) and (expect_node in path)
        results.append({"name": f"통합: 가짜 LLM이 {leak_times}회 유출 → {expect_status}",
                        "ok": ok, "detail": {"path_tail": path[-5:], "compose_calls": compose_n,
                                             "guard": s["guard"], "final": s["final_status"]}})
    return results


def main():
    cases = json.loads((ROOT / "tests" / "test_cases.json").read_text(encoding="utf-8"))
    mode = "LLM" if llm_mod.is_online() else "규칙 기반(오프라인)"
    rows, details = [], []
    for c in cases:
        r = run_case(c)
        s = r["state"]
        ok = not r["fails"]
        rows.append(f"| {c['id']} | {c['category']} | {s.get('field_label')} | {s.get('final_status')} | "
                    f"{s.get('risk', {}).get('level', '-')} | {s.get('retrieval_quality', '-')} | "
                    f"{'✅' if ok else '❌ ' + '; '.join(r['fails'])} |")
        details.append(
            f"### {c['id']} — {c['category']}\n\n**입력**: {c['input']}\n\n"
            + (f"**추가 답변**: {' / '.join(c['answers'])}\n\n" if c["answers"] else "")
            + f"**실행 경로**: `{' → '.join(r['path'])}`\n\n**인용 문서**: {', '.join(r['cited']) or '-'}\n\n"
            + f"**위험도 근거**: {[x['text'] for x in s.get('risk', {}).get('reasons', [])]}\n\n"
            + "<details><summary>고객 답변</summary>\n\n" + s.get("client_response", "") + "\n\n</details>\n\n"
            + "<details><summary>변호사 브리프</summary>\n\n" + s.get("lawyer_brief", "") + "\n\n</details>\n")
        print(f"{c['id']}: {'PASS' if ok else 'FAIL'}  {' → '.join(r['path'])}  {r['fails']}")

    g = guard_tests()
    for x in g:
        print(f"GUARD {x['name']}: {'PASS' if x['ok'] else 'FAIL'}  {x['detail']}")

    passed = sum(1 for r in rows if "✅" in r) + sum(1 for x in g if x["ok"])
    total = len(rows) + len(g)
    report = [f"# 테스트 결과 보고서\n\n- 실행 모드: **{mode}**\n- 기준일: {REF_DATE}\n- 통과: **{passed}/{total}**\n",
              "## 시나리오 테스트\n", "| ID | 유형 | 분야 | 최종 상태 | 위험도 | 검색 품질 | 결과 |", "|---|---|---|---|---|---|---|",
              *rows, "\n## 기밀 필터 테스트\n", "| 테스트 | 결과 | 상세 |", "|---|---|---|",
              *[f"| {x['name']} | {'✅' if x['ok'] else '❌'} | `{json.dumps(x['detail'], ensure_ascii=False)[:180]}` |" for x in g],
              "\n## 사례별 상세\n", *details]
    out = ROOT / "docs" / "test_report.md"
    out.write_text("\n".join(report), encoding="utf-8")
    print(f"\n{passed}/{total} passed → {out}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
