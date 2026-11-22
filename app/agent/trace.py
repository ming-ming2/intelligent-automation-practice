from datetime import datetime
from typing import Any


def step(node: str, summary: str) -> dict[str, Any]:
    """상태에 누적할 실행 기록 한 건을 생성한다."""
    entry = {"node": node, "summary": summary, "at": datetime.now().isoformat(timespec="seconds")}
    return {"execution_trace": [entry]}
