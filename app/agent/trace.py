from datetime import datetime
from typing import Any


def step(node: str, summary: str) -> dict[str, Any]:
    """Node 실행 기록 한 건. Node가 돌려주는 갱신값에 합쳐서 쓴다."""
    entry = {"node": node, "summary": summary, "at": datetime.now().isoformat(timespec="seconds")}
    return {"execution_trace": [entry]}
