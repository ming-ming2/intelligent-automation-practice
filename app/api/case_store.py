"""Console이 다루는 사례의 실행과 조회.

Graph 실행은 1~3분 걸리므로 요청 스레드가 아니라 백그라운드 스레드에서 돌린다.
Checkpointer(SQLite)가 Node마다 State를 저장하므로, 실행 중에 조회해도 지금까지의 실행 기록이 보인다.
사례 목록과 실행 오류는 Checkpointer와 별도의 SQLite 표에 둔다.

실행 중인 사례는 프로세스 메모리(running)로만 안다. 그래서 서버는 worker 하나로 띄운다.
"""

import logging
import sqlite3
import threading
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command, StateSnapshot

from app.agent.graph import build_graph
from app.agent.nodes.report import public_api_section
from app.agent.state import initial_state
from app.config import settings

logger = logging.getLogger(__name__)

WAITING_STATUS = {"clarification": "WAITING_INFO", "review": "WAITING_REVIEW"}


class CaseNotFound(Exception):
    pass


class CaseNotWaiting(Exception):
    """사례가 실행 중이거나, 요청이 가리키는 대기(interrupt)가 지금의 대기가 아니다."""


class CaseStore:
    def __init__(self, case_db: Path, checkpoint_db: Path) -> None:
        self.db = sqlite3.connect(case_db, check_same_thread=False)
        self.db_lock = threading.Lock()
        with self.db_lock, self.db:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS cases ("
                "case_id TEXT PRIMARY KEY, input_text TEXT NOT NULL, created_at TEXT NOT NULL, error TEXT)"
            )
        checkpointer = SqliteSaver(sqlite3.connect(checkpoint_db, check_same_thread=False))
        self.graph = build_graph(checkpointer)
        self.running: set[str] = set()
        self.running_lock = threading.Lock()

    def create(self, input_text: str) -> str:
        now = datetime.now()
        case_id = f"CASE-{now:%Y%m%d-%H%M%S}-{uuid4().hex[:4]}"
        with self.db_lock, self.db:
            self.db.execute(
                "INSERT INTO cases (case_id, input_text, created_at) VALUES (?, ?, ?)",
                (case_id, input_text, now.isoformat(timespec="seconds")),
            )
        with self.running_lock:
            self.running.add(case_id)
        self._launch(case_id, initial_state(input_text, case_id))
        return case_id

    def answer(self, case_id: str, interrupt_id: str, answer: str) -> None:
        self._resume(case_id, interrupt_id, "clarification", {"answer": answer})

    def review(self, case_id: str, interrupt_id: str, status: str, feedback: str) -> None:
        self._resume(case_id, interrupt_id, "review", {"status": status, "feedback": feedback})

    def list(self) -> list[dict[str, Any]]:
        with self.db_lock:
            rows = self.db.execute(
                "SELECT case_id, input_text, created_at, error FROM cases ORDER BY created_at DESC"
            ).fetchall()
        summaries = []
        for row in rows:
            running = row[0] in self.running
            summaries.append(self._summary(row, self._snapshot(row[0]), running))
        return summaries

    def detail(self, case_id: str) -> dict[str, Any]:
        row = self._row(case_id)
        # 실행 여부를 snapshot보다 먼저 읽는다. 반대 순서면, 그 사이에 실행이 끝났을 때
        # 끝나기 전의 snapshot을 「실행 스레드 없음」과 묶어 STOPPED로 잘못 판정한다.
        running = case_id in self.running
        snapshot = self._snapshot(case_id)
        interrupt = snapshot.interrupts[0] if snapshot.interrupts and not running else None
        values = snapshot.values
        return {
            **self._summary(row, snapshot, running),
            "waiting": {"id": interrupt.id, **interrupt.value} if interrupt else None,
            # 실행 기록은 Node가 끝나야 남으므로, 지금 실행 중이거나 멈춘 Node는 next로 알려 준다.
            "next": list(snapshot.next),
            # 보고서 없이 보류되어도 공개 API 결과와 표시 문구를 보이도록 따로 내보낸다.
            "public_api": public_api_section(values) if "api_status" in values else None,
            "state": {key: value for key, value in values.items() if key != "retrieval_rounds"},
        }

    def state(self, case_id: str) -> dict[str, Any]:
        self._row(case_id)
        return self._snapshot(case_id).values

    def _summary(self, row: tuple, snapshot: StateSnapshot, running: bool) -> dict[str, Any]:
        case_id, input_text, created_at, error = row
        values = snapshot.values
        return {
            "case_id": case_id,
            "input_text": input_text,
            "created_at": created_at,
            "status": self._status(running, error, snapshot),
            "case_type": values.get("case_type"),
            "is_urgent": values.get("is_urgent", False),
            "error": error,
        }

    @staticmethod
    def _status(running: bool, error: str | None, snapshot: StateSnapshot) -> str:
        if running:
            return "RUNNING"
        if error:
            return "FAILED"
        if snapshot.interrupts:
            return WAITING_STATUS[snapshot.interrupts[0].value["kind"]]
        if snapshot.next or not snapshot.values:
            # 끝나지 않았는데 이어서 실행할 스레드가 없다. 실행 중에 서버가 다시 시작되었다.
            return "STOPPED"
        return snapshot.values.get("execution_status", "STOPPED")

    def _resume(self, case_id: str, interrupt_id: str, kind: str, reply: dict[str, Any]) -> None:
        """지금의 대기와 같은 interrupt에 대한 요청만 받는다. 확인과 실행 예약을 한 잠금 안에서 한다."""
        self._row(case_id)
        with self.running_lock:
            snapshot = self._snapshot(case_id)
            interrupt = snapshot.interrupts[0] if snapshot.interrupts else None
            if (
                case_id in self.running
                or interrupt is None
                or interrupt.id != interrupt_id
                or interrupt.value["kind"] != kind
            ):
                raise CaseNotWaiting(case_id)
            self.running.add(case_id)
        self._launch(case_id, Command(resume=reply))

    def _launch(self, case_id: str, graph_input: Any) -> None:
        """running에 등록한 사례를 실행한다. 이전 실행의 오류는 지운다."""
        with self.db_lock, self.db:
            self.db.execute("UPDATE cases SET error = NULL WHERE case_id = ?", (case_id,))
        threading.Thread(target=self._run, args=(case_id, graph_input), daemon=True).start()

    def _run(self, case_id: str, graph_input: Any) -> None:
        try:
            self.graph.invoke(graph_input, self._config(case_id))
        except Exception as error:
            # traceback은 서버 로그에만 남기고, 화면에는 예외 종류와 메시지만 보인다.
            logger.exception("사례 %s 실행 실패", case_id)
            with self.db_lock, self.db:
                self.db.execute(
                    "UPDATE cases SET error = ? WHERE case_id = ?",
                    (f"{type(error).__name__}: {error}"[:500], case_id),
                )
        finally:
            with self.running_lock:
                self.running.discard(case_id)

    def _row(self, case_id: str) -> tuple:
        with self.db_lock:
            row = self.db.execute(
                "SELECT case_id, input_text, created_at, error FROM cases WHERE case_id = ?", (case_id,)
            ).fetchone()
        if row is None:
            raise CaseNotFound(case_id)
        return row

    def _snapshot(self, case_id: str) -> StateSnapshot:
        return self.graph.get_state(self._config(case_id))

    @staticmethod
    def _config(case_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": case_id}}


@cache
def case_store() -> CaseStore:
    """앱 시작 시(lifespan) 한 번 만든다. @cache는 첫 생성이 동시에 일어나는 것을 막지 못한다."""
    return CaseStore(settings.case_db, settings.checkpoint_db)
