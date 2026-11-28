"""Local investigation service and web console."""

from contextlib import asynccontextmanager
from pathlib import Path
from threading import RLock
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from .catalog import Catalog
from .ledger import Ledger, archive_url
from .replay import build_replay
from .workflow import build_graph

WEB = Path(__file__).with_name("web")


class Intake(BaseModel):
    title: str = Field(default="", max_length=300)
    artist: str = Field(default="", max_length=180)
    stock: str = Field(default="", max_length=40)
    year: int | None = Field(default=None, ge=1000, le=9999)
    baseline: bool = False
    catalog_id: Literal["george-iv", "prayer-in-the-mosque"] | None = None
    catalog_ref: str | None = Field(default=None, pattern="^[a-f0-9]{24}$")
    source_key: str | None = Field(default=None, max_length=100)


class Review(BaseModel):
    checkpoint_id: str = Field(min_length=1, max_length=100)
    result_version: int = Field(ge=0)
    review_id: str = Field(min_length=1, max_length=100)
    action: Literal["focus", "reject", "approve", "hold"]
    target: str | None = Field(default=None, max_length=100)
    reason: str = Field(default="", max_length=500)


def config(case_id):
    return {"configurable": {"thread_id": case_id}}


def create_app(data_dir: Path, snapshot_id: str, planner=None):
    lock = RLock()
    snapshot_dir = data_dir / "snapshots"

    @asynccontextmanager
    async def lifespan(app):
        app.state.ledger = Ledger(snapshot_dir / f"{snapshot_id}.sqlite")
        app.state.catalog = Catalog(app.state.ledger)
        with SqliteSaver.from_conn_string(str(data_dir / "investigations.sqlite")) as saver:
            app.state.saver = saver
            app.state.graph = build_graph(snapshot_dir, saver, planner)
            yield

    app = FastAPI(title="ARTTRACE", lifespan=lifespan)

    def read_state(request, case_id):
        result = request.app.state.graph.get_state(config(case_id))
        if not result.values:
            raise HTTPException(404, "조사 건을 찾을 수 없습니다.")
        return result

    def public_state(snapshot):
        values = dict(snapshot.values)
        values["checkpoint_id"] = snapshot.config["configurable"]["checkpoint_id"]
        values["records"] = {
            key: {field: value for field, value in record.items() if field != "raw"}
            for key, record in values.get("records", {}).items()
        }
        values.pop("reviews", None)
        values.pop("error", None)
        return values

    @app.get("/api/snapshot")
    def snapshot(request: Request):
        return request.app.state.ledger.metadata

    @app.get("/api/ledger")
    def search_ledger(request: Request, field: Literal["title", "artist", "stock"],
                      q: str = Query(min_length=1, max_length=300)):
        rows = request.app.state.ledger.search(**{field: q}, limit=26)
        return {
            "more": len(rows) > 25,
            "rows": [
                {**{k: v for k, v in row.items() if k != "raw"}, "archive_url": archive_url(row)}
                for row in rows[:25]
            ],
        }

    @app.get("/api/cases")
    def cases(request: Request):
        with lock:
            graph = request.app.state.graph
            saver = request.app.state.saver
            identifiers = {
                entry.config["configurable"]["thread_id"]
                for entry in saver.list(None)
            }
            summaries = []
            for case_id in identifiers:
                state = graph.get_state(config(case_id))
                if state.values:
                    summaries.append({
                        "case_id": case_id, "intake": state.values["intake"],
                        "status": state.values["status"], "updated_at": state.created_at,
                    })
            return sorted(summaries, key=lambda row: row["updated_at"] or "", reverse=True)

    @app.get("/api/catalog")
    def search_catalog(request: Request, q: str = Query(default="", max_length=300),
                       institution: str = Query(default="", max_length=300), page: int = Query(default=1, ge=1),
                       images: bool = False, source_links: bool = False):
        return request.app.state.catalog.search(q, institution, page, image_only=images, source_links=source_links)

    @app.get("/api/catalog/{identifier}")
    def catalog_entry(identifier: str, request: Request, q: str = Query(default="", max_length=300),
                      institution: str = Query(default="", max_length=300), images: bool = False, source_links: bool = False):
        catalog = request.app.state.catalog
        entry = catalog.entries.get(identifier)
        if entry is None:
            raise HTTPException(404, "작품 항목을 찾을 수 없습니다.")
        return {**entry, "navigation": catalog.browse(identifier, q, institution, images, source_links)}

    @app.post("/api/cases", status_code=201)
    def create_case(body: Intake, request: Request):
        intake = body.model_dump(exclude={"baseline"}, exclude_none=True)
        if body.catalog_ref or body.source_key:
            entry = request.app.state.catalog.entries.get(body.catalog_ref)
            row = next((row for row in entry["records"] if row["key"] == body.source_key), None) if entry else None
            if row is None:
                raise HTTPException(422, "작품에 연결된 장부 기록을 선택해 주세요.")
            intake.update({field: row[field] for field in ("title", "artist", "stock")})
        case_id = uuid4().hex
        with lock:
            request.app.state.graph.invoke({
                "case_id": case_id, "intake": intake,
                "snapshot_id": snapshot_id, "input_version": 1, "result_version": 0,
                "baseline": body.baseline, "status": "RUNNING", "trace": [],
            }, config(case_id))
            return public_state(read_state(request, case_id))

    @app.get("/api/cases/{case_id}")
    def get_case(case_id: str, request: Request):
        with lock:
            return public_state(read_state(request, case_id))

    @app.get("/api/cases/{case_id}/replay")
    def replay(case_id: str, request: Request):
        with lock:
            latest = read_state(request, case_id)
            frames = build_replay(request.app.state.graph.get_state_history(config(case_id)))
            return {"checkpoint_id": latest.config["configurable"]["checkpoint_id"], "frames": frames}

    @app.get("/api/cases/{case_id}/records/{key}")
    def get_record(case_id: str, key: str, request: Request):
        with lock:
            state = read_state(request, case_id).values
            if key not in state.get("records", {}):
                raise HTTPException(404, "이 조사에서 찾은 기록에 해당하지 않습니다.")
            record = Ledger(snapshot_dir / f"{state['snapshot_id']}.sqlite").record(key)
            if record is None:
                raise HTTPException(404, "장부에서 기록을 찾을 수 없습니다.")
            return {**record, "archive_url": archive_url(record)}

    @app.post("/api/cases/{case_id}/clarify")
    def clarify(case_id: str, body: Intake, request: Request):
        with lock:
            state = read_state(request, case_id)
            if state.values["status"] != "NEEDS_INFO":
                raise HTTPException(409, "추가 정보를 기다리는 조사 건만 수정할 수 있습니다.")
            details = body.model_dump(exclude={"baseline", "catalog_ref", "source_key", "catalog_id"}, exclude_none=True)
            request.app.state.graph.invoke(Command(resume=details), config(case_id))
            return public_state(read_state(request, case_id))

    @app.post("/api/cases/{case_id}/review")
    def review(case_id: str, body: Review, request: Request):
        with lock:
            current = read_state(request, case_id)
            values = current.values
            previous = values.get("reviews", {}).get(body.review_id)
            if previous:
                if previous == body.model_dump():
                    return public_state(current)
                raise HTTPException(409, "같은 검토 ID로 다른 결정을 저장할 수 없습니다.")
            if (
                values["status"] != "REVIEW_PENDING"
                or body.result_version != values["result_version"]
                or body.checkpoint_id != current.config["configurable"]["checkpoint_id"]
            ):
                raise HTTPException(409, "결과가 변경됐습니다. 최신 결과를 확인해 주세요.")
            if body.action in ("reject", "focus"):
                known = any(body.target in group["members"] for group in values.get("groups", []))
                if not known:
                    raise HTTPException(422, "현재 후보를 선택해 주세요.")
                if not body.reason.strip():
                    raise HTTPException(422, "판단 사유를 입력해 주세요.")
            if body.action == "approve" and (
                values.get("verified_version") != body.result_version or not values.get("selected")
            ):
                raise HTTPException(422, "근거가 검증된 조사 대상을 먼저 선택해 주세요.")
            if body.action == "hold" and not body.reason.strip():
                raise HTTPException(422, "보류 사유를 입력해 주세요.")
            request.app.state.graph.invoke(Command(resume=body.model_dump()), config(case_id))
            return public_state(read_state(request, case_id))

    if WEB.is_dir():
        app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
