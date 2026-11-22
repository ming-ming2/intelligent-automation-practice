import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from app.scenario_runner import RESULTS_DIR, SCENARIOS_PATH, expectation_met

router = APIRouter(tags=["test-results"])


@router.get("/test-results")
def list_test_results() -> list[dict[str, Any]]:
    """시나리오별 최신 실행 결과를 반환한다. 보고서 내용의 수동 검토 기록은 TEST_PLAN에 정리한다."""
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    latest = {path.stem.split("_")[0]: path for path in sorted(RESULTS_DIR.glob("TC-*_*.json"))}
    rows = []
    for scenario in scenarios:
        row = {
            "id": scenario["id"],
            "title": scenario["title"],
            "input": scenario["input"],
            "expected_nodes": scenario["expected_nodes"],
        }
        if path := latest.get(scenario["id"]):
            row |= read_result(path, scenario)
        rows.append(row)
    return rows


def read_result(path: Path, scenario: dict[str, Any]) -> dict[str, Any]:
    """시나리오 결과를 읽는다. 파일을 읽지 못하면 해당 시나리오에 read_error를 표시한다."""
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        state = record["state"]
        return {
            "executed_at": record["executed_at"],
            "status": state["execution_status"],
            "api_status": state.get("api_status"),
            "path": [entry["node"] for entry in state["execution_trace"]],
            "matched": expectation_met(scenario, state),
            "result_file": path.name,
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {"result_file": path.name, "read_error": True}
