import json
import sqlite3
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, Response
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from .config import RUNTIME, SNAPSHOTS, OPENAI_KEY, ETHERSCAN_KEY
from .models import CaseInput, ReviewInput
from .store import Store, now
from .knowledge import Knowledge
from .blockchain import Blockchain
from .graph import build_graph, Reasoner
from .presentation import localize_case


class Engine:
    def __init__(self, runtime=RUNTIME, reasoner=None):
        runtime.mkdir(parents=True, exist_ok=True)
        self.store = Store(runtime / "cases.sqlite")
        self.knowledge = Knowledge(runtime / "chroma")
        self.blockchain = Blockchain()
        self.conn = sqlite3.connect(str(runtime / "checkpoints.sqlite"), check_same_thread=False)
        self.reasoner = reasoner or Reasoner()
        self.graph = build_graph(self.knowledge, self.blockchain, self.store, SqliteSaver(self.conn), self.reasoner)
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.busy = set()
        self.lock = threading.Lock()

    def config(self, case_id):
        return {"configurable": {"thread_id": case_id}, "recursion_limit": 100}

    def submit(self, case_id, command):
        with self.lock:
            if case_id in self.busy:
                raise HTTPException(409, "이미 실행 중인 조사입니다")
            self.busy.add(case_id)
        current = self.store.get(case_id)
        current["status"] = "RUNNING"
        self.store.save(case_id, current)
        self.executor.submit(self.run, case_id, command)

    def run(self, case_id, command):
        config = self.config(case_id)
        try:
            for update in self.graph.stream(command, config, stream_mode="updates"):
                current = self.store.get(case_id)
                for node, patch in update.items():
                    if node == "__interrupt__":
                        current["status"] = "AWAITING_REVIEW"
                        self.store.event(case_id, "human_review", "waiting", "LangGraph interrupt(): 담당자 검토를 기다립니다")
                    elif isinstance(patch, dict):
                        current.update(patch)
                self.store.save(case_id, current)
        except Exception as exc:
            current = self.store.get(case_id)
            # Never include URLs/keys or raw provider errors in UI/logs.
            message = str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__}: 외부 서비스 또는 실행 오류. 설정과 서비스 상태를 확인하세요."
            current.update(status="FAILED", error=message)
            self.store.save(case_id, current)
            self.store.event(case_id, "workflow", "failed", message)
        finally:
            with self.lock:
                self.busy.discard(case_id)

    def create(self, request):
        case_id = uuid.uuid4().hex[:12]
        payload = {"id": case_id, "request": request.model_dump(), "created_at": now(), "status": "QUEUED"}
        self.store.save(case_id, payload)
        self.submit(case_id, payload)
        return {"id": case_id}

    def detail(self, case_id):
        payload = self.store.get(case_id)
        if payload is None:
            raise HTTPException(404, "조사 건을 찾을 수 없습니다")
        payload["events"] = self.store.events(case_id)
        return localize_case(payload)

    def close(self):
        self.executor.shutdown(wait=True)
        self.conn.close()
        self.store.conn.close()


@asynccontextmanager
async def lifespan(app):
    app.state.engine = Engine()
    yield
    app.state.engine.close()


app = FastAPI(title="ChainGuard AI", version="0.1.0", lifespan=lifespan)


@app.get("/api/health")
def health():
    engine = app.state.engine
    return {"status": "ok", "reasoning_mode": engine.reasoner.mode, "live_available": bool(ETHERSCAN_KEY), **engine.knowledge.describe()}


@app.get("/api/demo-cases")
def demo_cases():
    result = []
    definitions = [
        ("public-reference", "공개 거래 사전 조사", "거래 내역과 상대방 관계를 확인하고 관련 지침에 따라 미확인 항목을 정리해 주세요.", "실제 공개 거래 · 업무 요청은 합성 · 불법성 전제 없음", ""),
        ("public-reference", "검색 근거 보완", "거래 목적과 고객확인에 관련된 공식 지침을 확보해 주세요.", "동일한 실제 거래 · 실패 질의로 재검색을 검증하는 통제 사례", "xqzvbl noplkg"),
        ("sanctions-reference", "공식 목록 일치 검토", "대상 주소와 현재 OFAC 목록의 정확 일치를 확인하고 담당자 검토용 근거를 정리해 주세요.", "실제 제재 목록 · 현재 스냅샷 기준", ""),
        ("counterparty-2", "제한된 거래 정보 검토", "관측 가능한 거래와 조사 한계를 구분하고 필요한 추가 정보를 정리해 주세요.", "실제 공개 거래 · 제한된 조회 범위", ""),
        ("public-reference", "거래 목적 담당자 확인", "공개 거래로 확인할 수 없는 거래 목적과 증빙을 구분하고 담당자 확인 항목을 작성해 주세요.", "실제 공개 거래 + 합성 담당자 확인 시나리오", ""),
    ]
    for i, (stem, title, reason, description, query) in enumerate(definitions, 1):
        path = SNAPSHOTS / f"{stem}.json"
        if not path.exists():
            continue
        snapshot = json.loads(path.read_text())
        result.append({"key": f"TC-{i:02}", "title": title, "reason": reason, "description": description,
                       "address": snapshot["address"], "start_block": snapshot["start_block"], "end_block": snapshot["end_block"],
                       "initial_query": query, "mode": "snapshot", "transaction_count": len(snapshot["transactions"]), "collected_at": snapshot["collected_at"], "source_url": snapshot["source_url"]})
    return result


@app.get("/api/cases")
def list_cases():
    return [{"id": c["id"], "title": c["request"]["title"], "address": c["request"]["address"], "status": c["status"], "created_at": c["created_at"], "priority": c.get("report", {}).get("priority")} for c in app.state.engine.store.list()]


@app.post("/api/cases", status_code=202)
def create_case(request: CaseInput):
    if not app.state.engine.knowledge.chunks:
        raise HTTPException(503, "문서가 없습니다. collect_data.py로 공식 자료를 수집하세요.")
    return app.state.engine.create(request)


@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    return app.state.engine.detail(case_id)


@app.post("/api/cases/{case_id}/review", status_code=202)
def review_case(case_id: str, review: ReviewInput):
    engine = app.state.engine
    case = engine.detail(case_id)
    if case["status"] != "AWAITING_REVIEW":
        raise HTTPException(409, "담당자 검토 대기 상태에서만 재개할 수 있습니다")
    snapshot = engine.graph.get_state(engine.config(case_id))
    if not snapshot.next:
        raise HTTPException(409, "재개할 LangGraph 체크포인트가 없습니다")
    engine.submit(case_id, Command(resume=review.model_dump()))
    return {"id": case_id, "status": "RUNNING"}


@app.get("/api/cases/{case_id}/report")
def download_report(case_id: str):
    case = app.state.engine.detail(case_id)
    if "report" not in case:
        raise HTTPException(409, "보고서가 아직 생성되지 않았습니다")
    content = {"case_id": case_id, "request": case["request"], "status": case["status"], "report": case["report"]}
    return Response(json.dumps(content, ensure_ascii=False, indent=2), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="chainguard-{case_id}.json"'})


@app.get("/api/workflow", response_class=PlainTextResponse)
def workflow():
    return app.state.engine.graph.get_graph().draw_mermaid()
