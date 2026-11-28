"""그래프 실행 헬퍼: interrupt(추가 질문·변호사 검토)를 콜백으로 처리하며 끝까지 실행한다."""
from __future__ import annotations

import uuid
from typing import Callable

from langgraph.types import Command

from .graph import get_graph


def start(text: str, thread_id: str | None = None, reference_date: str | None = None) -> tuple[dict, dict, str]:
    """첫 실행. (state, interrupt_payload 또는 {}, thread_id) 반환."""
    tid = thread_id or str(uuid.uuid4())
    cfg = {"configurable": {"thread_id": tid}}
    init = {"client_input": text, "clarifications": [], "info_round": 0}
    if reference_date:
        init["reference_date"] = reference_date
    out = get_graph().invoke(init, cfg)
    return out, _pending(out), tid


def resume(thread_id: str, value) -> tuple[dict, dict]:
    cfg = {"configurable": {"thread_id": thread_id}}
    out = get_graph().invoke(Command(resume=value), cfg)
    return out, _pending(out)


def _pending(out: dict) -> dict:
    itr = out.get("__interrupt__")
    if not itr:
        return {}
    return itr[0].value


def run_to_end(text: str, *, on_ask: Callable[[dict], str], on_review: Callable[[dict], dict],
               reference_date: str | None = None, max_steps: int = 10) -> dict:
    state, pending, tid = start(text, reference_date=reference_date)
    steps = 0
    while pending and steps < max_steps:
        steps += 1
        if pending["type"] == "ask_client":
            state, pending = resume(tid, on_ask(pending))
        elif pending["type"] == "human_review":
            state, pending = resume(tid, on_review(pending))
        else:
            break
    state["thread_id"] = tid
    return state


def path_of(state: dict) -> list[str]:
    return [t["node"] for t in state.get("trace", [])]
