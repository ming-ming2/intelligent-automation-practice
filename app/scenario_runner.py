"""tests/scenarios.json의 시나리오를 실제 Graph로 실행하고 실행 경로를 출력한다.

실행: python -m app.scenario_runner [TC-01 TC-02 ...]   (인자가 없으면 전체)

추가 질문에는 시나리오의 answers를, 담당자 검토에는 reviews를 차례로 넣는다.
준비된 검토 결정이 떨어지면 검토 대기 상태로 남긴다.
stop_after가 있으면 그 Node까지만 실행한다. 검증 대상이 아닌 뒤쪽 Node에 LLM 호출을 쓰지 않기 위해서다.
실행 결과는 사람이 보고서 내용을 확인할 수 있도록 results/에 저장한다.
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from langgraph.types import Command

from app.agent.graph import build_graph
from app.agent.state import initial_state
from app.config import PROJECT_ROOT, settings

SCENARIOS_PATH = PROJECT_ROOT / "tests" / "scenarios.json"
RESULTS_DIR = PROJECT_ROOT / "results"


def run(scenario: dict[str, Any]) -> dict[str, Any]:
    settings.police_api_mock_result = scenario.get("police_mock_result", "normal")
    graph = build_graph()
    config = {"configurable": {"thread_id": scenario["id"]}}
    stop_after = [scenario["stop_after"]] if "stop_after" in scenario else None
    answers = list(scenario.get("answers", []))
    reviews = list(scenario.get("reviews", []))

    graph.invoke(initial_state(scenario["input"], scenario["id"]), config, interrupt_after=stop_after)
    while interrupts := graph.get_state(config).interrupts:
        request = interrupts[0].value
        if request["kind"] == "clarification":
            reply = {"answer": answers.pop(0) if answers else ""}
        elif reviews:
            reply = reviews.pop(0)
        else:
            break
        graph.invoke(Command(resume=reply), config, interrupt_after=stop_after)

    snapshot = graph.get_state(config)
    if snapshot.interrupts:
        return {**snapshot.values, "execution_status": "WAITING_REVIEW"}
    if snapshot.next:
        return {**snapshot.values, "execution_status": "STOPPED"}
    return snapshot.values


def save(scenario: dict[str, Any], state: dict[str, Any]) -> Path:
    """맨 앞에 안내마다 인용한 원문 조각을 붙여 두고, 그 뒤에 State 전체를 남긴다."""
    executed_at = datetime.now()
    record = {
        "scenario": scenario,
        "executed_at": executed_at.isoformat(timespec="seconds"),
        "guidance_with_evidence": guidance_with_evidence(state),
        "state": {key: value for key, value in state.items() if key != "retrieval_rounds"},
    }
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{scenario['id']}_{executed_at:%Y%m%d-%H%M%S}.json"
    # 다 쓴 뒤에 이름을 바꾼다. 쓰는 도중의 파일을 테스트 결과 API가 읽지 않게 한다.
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)
    return path


def guidance_with_evidence(state: dict[str, Any]) -> list[dict[str, Any]]:
    written = state.get("final_report") or state.get("draft_report")
    if not written:
        return []
    docs_by_id = {doc["chunk_id"]: doc for doc in state["retrieved_docs"]}
    keys = ("chunk_id", "title", "section", "content")
    return [
        {
            "text": item["text"],
            "evidence": [
                {key: docs_by_id[cid][key] for key in keys} if cid in docs_by_id else {"chunk_id": cid}
                for cid in item["chunk_ids"]
            ],
        }
        for item in written["guidance"]
    ]


def contains_in_order(path: list[str], expected: list[str]) -> bool:
    remaining = iter(path)
    return all(node in remaining for node in expected)


def expectation_met(scenario: dict[str, Any], state: dict[str, Any]) -> bool:
    """실행 경로, 종료 상태, 공개 API 상태를 시나리오의 기대값과 비교한다. Console의 테스트 결과 화면도 쓴다."""
    path = [entry["node"] for entry in state["execution_trace"]]
    checks = [contains_in_order(path, scenario["expected_nodes"])]
    if expected := scenario.get("expected_status"):
        checks.append(state["execution_status"] == expected)
    if expected := scenario.get("expected_api_status"):
        checks.append(state.get("api_status") == expected)
    return all(checks)


def report(scenario: dict[str, Any], state: dict[str, Any]) -> bool:
    print(f"\n[{scenario['id']}] {scenario['title']}")
    for number, entry in enumerate(state["execution_trace"], start=1):
        print(f"  {number:2}. {entry['node']} — {entry['summary']}")
    print(f"  상태: {state['execution_status']} / 공개 API: {state.get('api_status', '-')}")
    if notice := state.get("hold_reason"):
        print(f"  종료 사유: {notice}")
    for number, record in enumerate(state["validation_history"], start=1):
        if not record["passed"]:
            print(f"  검증 지적({number}회차): {' / '.join(record['issues'])}")

    passed = expectation_met(scenario, state)
    print(f"  기대 결과 일치: {'예' if passed else '아니오'}")
    return passed


def main() -> None:
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    selected = [s for s in scenarios if not sys.argv[1:] or s["id"] in sys.argv[1:]]
    results = {}
    for scenario in selected:
        state = run(scenario)
        results[scenario["id"]] = report(scenario, state)
        print(f"  결과 저장: {save(scenario, state).relative_to(PROJECT_ROOT)}")
    print(f"\n일치 {sum(results.values())}/{len(results)}: "
          + ", ".join(f"{sid} {'O' if ok else 'X'}" for sid, ok in results.items()))


if __name__ == "__main__":
    main()
