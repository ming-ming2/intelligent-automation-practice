"""Integration cases use real downloaded docs and actual-chain snapshots.

Only missing-result/error/threshold tests use explicitly controlled data.
"""
import json
import sqlite3
import uuid
from pathlib import Path
import pytest
from pydantic import ValidationError
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from app.config import SNAPSHOTS
from app.blockchain import Blockchain, DataUnavailable, analyze
from app.graph import build_graph, Reasoner, MAX_SEARCHES
from app.knowledge import Knowledge
from app.models import CaseInput, ReviewInput
from app.store import Store


@pytest.fixture(scope="module")
def knowledge(tmp_path_factory):
    assert (SNAPSHOTS / "documents.json").exists(), "Run scripts/collect_data.py first"
    return Knowledge(tmp_path_factory.mktemp("chroma"), api_key="")


@pytest.fixture
def harness(tmp_path, knowledge):
    store = Store(tmp_path / "cases.sqlite")
    conn = sqlite3.connect(str(tmp_path / "checkpoints.sqlite"), check_same_thread=False)
    graph = build_graph(knowledge, Blockchain(), store, SqliteSaver(conn), Reasoner(key=""))
    yield graph, store, conn
    conn.close()
    store.conn.close()


def start(graph, stem="public-reference", **changes):
    data = json.loads((SNAPSHOTS / f"{stem}.json").read_text())
    request = CaseInput(title="통합 테스트 조사", address=data["address"], reason="공개 거래의 관측 사실과 공식 지침을 대조하고 거래 목적을 확인해 주세요.", start_block=data["start_block"], end_block=data["end_block"]).model_dump()
    request.update(changes)
    case_id = uuid.uuid4().hex
    config = {"configurable": {"thread_id": case_id}, "recursion_limit": 100}
    result = graph.invoke({"id": case_id, "request": request}, config)
    return result, config


def test_01_public_case_retrieves_real_citations_and_pauses(harness):
    graph, store, _ = harness
    state, config = start(graph)
    assert state["status"] == "AWAITING_REVIEW"
    assert state["report"]["stage"] == "DRAFT"
    assert state["analysis"]["transaction_count"] > 0
    assert state["report"]["evidence"]
    assert graph.get_state(config).next == ("human_review",)
    actual = {x["id"]: x for x in json.loads((SNAPSHOTS / "documents.json").read_text())}
    for citation in state["report"]["evidence"]:
        assert citation["text"] == actual[citation["id"]]["text"]
        assert citation["page"] == actual[citation["id"]]["page"]


def test_02_sanctions_exact_match_preserved(harness):
    graph, _, _ = harness
    state, _ = start(graph, "sanctions-reference")
    assert any(m["match_type"] == "direct" for m in state["matches"])
    assert state["report"]["priority"] == "HIGH"
    assert state["sanctions"]["sha256"]


def test_03_failed_search_rewrites_and_recovers(harness):
    graph, store, _ = harness
    state, _ = start(graph, initial_query="xqzvbl noplkg")
    assert state["retrieval_history"][0]["evidence_ids"] == []
    assert state["searches"] >= 2
    assert state["evidence"]
    assert any(e["node"] == "rewrite_query" for e in store.events(state["id"]))


def test_04_human_request_resumes_and_expands_with_evidence(harness):
    graph, store, _ = harness
    state, config = start(graph)
    prior_searches = state["searches"]
    result = graph.invoke(Command(resume={"decision": "investigate", "comment": "거래 상대방의 공개 기록을 추가 확인해 주세요.", "reviewer": "테스트 담당자", "evidence_status": "unverified"}), config)
    assert result["searches"] > prior_searches
    assert result["expansions"]
    assert any(e["status"] == "collected" for e in result["expansions"])
    citations = {e["id"] for e in result["report"]["evidence"]}
    for expansion in result["expansions"]:
        assert expansion["evidence_ids"]
        assert set(expansion["evidence_ids"]) <= citations
    assert result["searches"] <= MAX_SEARCHES
    assert result["status"] == "AWAITING_REVIEW"
    final = graph.invoke(Command(resume={"decision": "approve", "comment": "추가 조회 결과와 조사 한계를 확인했습니다.", "reviewer": "테스트 담당자"}), config)
    assert final["status"] == "COMPLETED"
    assert len(final["report"]["review_history"]) == 2


def test_05_limited_case_can_be_deferred(harness):
    graph, _, _ = harness
    state, config = start(graph, "counterparty-2")
    assert state["report"]["limitations"]
    result = graph.invoke(Command(resume={"decision": "defer", "comment": "거래 목적과 증빙을 확인할 수 없어 보류합니다."}), config)
    assert result["status"] == "DEFERRED"
    assert result["report"]["stage"] == "DEFERRED"


def test_checkpoint_survives_process_recreation(tmp_path, knowledge):
    checkpoint = tmp_path / "checkpoint.sqlite"
    store = Store(tmp_path / "cases.sqlite")
    first = sqlite3.connect(str(checkpoint), check_same_thread=False)
    graph = build_graph(knowledge, Blockchain(), store, SqliteSaver(first), Reasoner(key=""))
    state, config = start(graph)
    first.close()
    second = sqlite3.connect(str(checkpoint), check_same_thread=False)
    restored = build_graph(knowledge, Blockchain(), store, SqliteSaver(second), Reasoner(key=""))
    result = restored.invoke(Command(resume={"decision": "approve", "comment": "재시작 후 체크포인트에서 검토 완료했습니다."}), config)
    assert result["id"] == state["id"]
    assert result["status"] == "COMPLETED"
    second.close()


def test_no_evidence_stops_at_budget_and_keeps_sanctions(tmp_path):
    class EmptyKnowledge:
        def search(self, query):
            return []
    store = Store(tmp_path / "cases.sqlite")
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    graph = build_graph(EmptyKnowledge(), Blockchain(), store, SqliteSaver(conn), Reasoner(key=""))
    state, _ = start(graph, "sanctions-reference")
    assert state["searches"] == MAX_SEARCHES
    assert state["report"]["priority"] == "HIGH"
    assert not state["report"]["evidence"]
    assert any("근거" in t for t in state["report"]["limitations"])
    conn.close()


def test_unknown_snapshot_raises_instead_of_empty_success():
    with pytest.raises(DataUnavailable):
        Blockchain().fetch("0x" + "1" * 40, 0, 99999999, "snapshot")


def test_input_range_and_review_validation():
    with pytest.raises(ValidationError):
        CaseInput(title="조사", address="0x" + "1"*40, reason="테스트", start_block=100, end_block=10)
    with pytest.raises(ValidationError):
        ReviewInput(decision="approve", comment="")


def test_failed_transactions_excluded_and_precision_preserved():
    # Explicit synthetic unit fixture: never shipped as actual blockchain data.
    address = "0x" + "1"*40
    other = "0x" + "2"*40
    data = {"transactions": [
        {"hash": "synthetic-a", "from": address, "to": other, "success": True, "value_wei": "1000000000000000001"},
        {"hash": "synthetic-b", "from": address, "to": other, "success": False, "value_wei": "5000000000000000000"}], "complete": True}
    result = analyze(data, address)
    assert result["sent_eth"] == "1.000000000000000001"
    assert result["failed_count"] == 1
