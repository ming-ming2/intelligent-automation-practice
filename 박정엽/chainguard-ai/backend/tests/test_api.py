import json
import time
from fastapi.testclient import TestClient
from app import main
from app.config import SNAPSHOTS
from app.graph import Reasoner


def test_browser_contract_create_review_download_and_validation(tmp_path, monkeypatch):
    cls = main.Engine
    monkeypatch.setattr(main, "Engine", lambda: cls(runtime=tmp_path, reasoner=Reasoner(key="")))
    with TestClient(main.app) as client:
        assert client.get("/api/health").json()["chunk_count"] > 0
        assert len(client.get("/api/demo-cases").json()) == 5
        assert "human_review" in client.get("/api/workflow").text
        demo = client.get("/api/demo-cases").json()[0]
        request = {k: demo[k] for k in ("title", "address", "reason", "start_block", "end_block", "mode", "initial_query")}
        assert client.post("/api/cases", json={**request, "address": "invalid"}).status_code == 422
        response = client.post("/api/cases", json=request)
        assert response.status_code == 202
        case_id = response.json()["id"]
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            state = client.get(f"/api/cases/{case_id}").json()
            if state["status"] == "AWAITING_REVIEW" and case_id not in main.app.state.engine.busy:
                break
            time.sleep(0.01)
        assert state["status"] == "AWAITING_REVIEW"
        assert state["report"]["stage"] == "DRAFT"
        assert state["report"]["evidence"][0]["summary_ko"]
        assert client.post(f"/api/cases/{case_id}/review", json={"decision": "approve", "comment": ""}).status_code == 422
        assert client.post(f"/api/cases/{case_id}/review", json={"decision": "approve", "comment": "보고서 근거와 미확인 항목을 확인했습니다."}).status_code == 202
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            state = client.get(f"/api/cases/{case_id}").json()
            if state["status"] == "COMPLETED":
                break
            time.sleep(0.01)
        assert state["status"] == "COMPLETED"
        report = client.get(f"/api/cases/{case_id}/report")
        assert report.headers["content-type"] == "application/json"
        assert report.json()["report"]["stage"] == "FINAL"
        assert report.json()["report"]["evidence"][0]["summary_label"] == "한국어 편집 요약 · 공식 번역 아님"
        assert client.post(f"/api/cases/{case_id}/review", json={"decision": "approve", "comment": "중복 검토 시도"}).status_code == 409
        assert client.get("/api/cases/not-a-case").status_code == 404
