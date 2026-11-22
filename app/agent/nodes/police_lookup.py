from typing import Any

from app.agent.state import SafeFindState
from app.agent.trace import step
from app.services.police_api import TARGET_LABELS, PoliceApiResult, build_conditions, police_client


def lookup_police_api(state: SafeFindState) -> dict[str, Any]:
    target = state.get("public_lookup", "NONE")
    if target == "NONE":
        return {"api_status": "SKIPPED", **step("lookup_police_api", "공개 API 조회 대상 아님")}

    seen_place = state.get("case_facts", {}).get("seen_place")
    result = police_client().lookup(target, build_conditions(target, state["case_type"], seen_place))
    return {
        "api_results": [result],
        "api_status": result["status"],
        **step("lookup_police_api", f"{TARGET_LABELS[target]} 조회 {outcome(result)}"),
    }


def outcome(result: PoliceApiResult) -> str:
    if result["status"] == "FAILED":
        return f"실패: {result['error']}"
    if result["status"] == "NO_RESULT":
        return "결과 0건"
    return f"{result['total_count']}건"
