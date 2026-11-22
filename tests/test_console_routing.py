import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.exceptions import HTTPException

from app.main import ConsoleFiles


def test_missing_api_stays_json_and_console_route_serves_html(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>Console</title>", encoding="utf-8")
    app = FastAPI()
    app.mount("/", ConsoleFiles(directory=tmp_path, html=True))
    with TestClient(app) as client:
        missing = client.get("/api/missing")
        assert missing.status_code == 404
        assert missing.json() == {"detail": "Not Found"}
        assert client.get("/cases/sample/space").text.startswith("<!doctype html>")


def test_windows_api_path_cannot_fall_back_to_console(tmp_path):
    files = ConsoleFiles(directory=tmp_path, html=True)
    with pytest.raises(HTTPException) as error:
        asyncio.run(files.get_response(r"api\missing", {"method": "GET"}))
    assert error.value.status_code == 404
