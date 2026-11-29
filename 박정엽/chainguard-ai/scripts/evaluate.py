"""Run five reproducible business cases; save actual, not invented results."""
import json
import sqlite3
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from app.blockchain import Blockchain
from app.graph import build_graph, Reasoner
from app.knowledge import Knowledge
from app.models import CaseInput
from app.store import Store
from app.config import SNAPSHOTS

SCENARIOS = [
    ("TC-01", "공개 거래 조사 및 검토 완료", "public-reference", "", "approve"),
    ("TC-02", "공식 제재 목록 직접 일치", "sanctions-reference", "", "approve"),
    ("TC-03", "검색 결과 부족 후 재검색", "public-reference", "xqzvbl noplkg", "approve"),
    ("TC-04", "담당자 추가 조사 및 재개", "public-reference", "", "investigate"),
    ("TC-05", "제한된 정보로 판단 보류", "counterparty-2", "", "defer"),
]


def main():
    results = []
    with tempfile.TemporaryDirectory(prefix="chainguard-evaluation-") as temp:
        root = Path(temp)
        knowledge = Knowledge(root / "chroma", api_key="")
        store = Store(root / "cases.sqlite")
        conn = sqlite3.connect(str(root / "checkpoints.sqlite"), check_same_thread=False)
        graph = build_graph(knowledge, Blockchain(), store, SqliteSaver(conn), Reasoner(key=""))
        for case_id, title, stem, query, decision in SCENARIOS:
            snapshot = json.loads((SNAPSHOTS / f"{stem}.json").read_text())
            request = CaseInput(title=title, address=snapshot["address"], reason="실제 공개 거래와 공식 지침을 대조하고, 거래 목적과 미확인 정보를 정리해 주세요.", start_block=snapshot["start_block"], end_block=snapshot["end_block"], initial_query=query).model_dump()
            uid = uuid.uuid4().hex
            config = {"configurable": {"thread_id": uid}, "recursion_limit": 100}
            began = time.perf_counter()
            state = graph.invoke({"id": uid, "request": request}, config)
            interrupted = graph.get_state(config).next == ("human_review",)
            state = graph.invoke(Command(resume={"decision": decision, "comment": "공개 데이터의 한계를 확인했습니다. 상대방 거래를 추가 확인해 주세요." if decision == "investigate" else "조사 범위와 근거, 미확인 정보를 검토했습니다."}), config)
            if decision == "investigate":
                state = graph.invoke(Command(resume={"decision": "approve", "comment": "추가 조사 결과와 한계를 확인했습니다."}), config)
            checks = {"human_interrupt": interrupted, "citations_exist": bool(state["report"]["evidence"]), "terminal_status": state["status"] == ("DEFERRED" if decision == "defer" else "COMPLETED")}
            if case_id == "TC-02":
                checks["direct_match"] = any(m["match_type"] == "direct" for m in state["matches"])
            if query:
                checks["rewrite_recovered"] = not state["retrieval_history"][0]["evidence_ids"] and bool(state["retrieval_history"][1]["evidence_ids"])
            if decision == "investigate":
                checks["real_expansion"] = any(e["status"] == "collected" and len(e["transactions"]) > 0 for e in state["expansions"])
            result = {"id": case_id, "title": title, "address": snapshot["address"], "blocks": [request["start_block"], request["end_block"]],
                      "source_url": snapshot["source_url"], "snapshot_sha256": snapshot["raw_sha256"], "collected_at": snapshot["collected_at"],
                      "passed": all(checks.values()), "checks": checks, "status": state["status"], "priority": state["report"]["priority"],
                      "elapsed_seconds": round(time.perf_counter() - began, 4), "searches": state["searches"],
                      "retrieval_history": state["retrieval_history"], "expansion_counts": [len(e["transactions"]) for e in state["expansions"]],
                      "events": store.events(uid)}
            results.append(result)
            print(f"{case_id}: {'PASS' if result['passed'] else 'FAIL'} / {state['status']} / {state['searches']} searches")
        output = {"executed_at": datetime.now(timezone.utc).isoformat(), "engine": "LOCAL_RULES (not an LLM evaluation)", "retrieval": knowledge.mode,
                  "data_level": "B: real transactions/documents + synthetic business requests; controlled failed query in TC-03", "results": results,
                  "limitations": ["No ground truth for money laundering; no detection accuracy claimed", "LLM and live Etherscan paths require credentials and are not covered here"]}
        (ROOT / "docs/evaluation-results.json").write_text(json.dumps(output, ensure_ascii=False, indent=2))
        conn.close()
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
