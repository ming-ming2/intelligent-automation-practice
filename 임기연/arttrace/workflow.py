"""Checkpointed investigation workflow."""

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .domain import evaluate, verify_event
from .ledger import Ledger, normalize
from .planner import PlannerUnavailable


class Investigation(TypedDict, total=False):
    case_id: str
    intake: dict
    snapshot_id: str
    input_version: int
    result_version: int
    verified_version: int | None
    status: str
    records: dict
    groups: list
    events: dict
    selected: str | None
    focus: str | None
    rejected: list
    query_keys: list
    followups: int
    baseline: bool
    reason: str
    error: str
    trace: list
    reviews: dict
    task: dict


def trace(state, kind, **details):
    return [*state.get("trace", []), {
        "kind": kind, "at": datetime.now(UTC).isoformat(), **details,
    }]


def elapsed_ms(start):
    return round((perf_counter() - start) * 1000, 1)


STOCK_REFERENCE = re.compile(r"\bstock\s+(?:no\.?|number)\s*[:#]?\s*([A-Z]?\d{2,7})\b", re.I)
PAGE_REFERENCE = re.compile(
    r"\bstock book\s+(\d{1,3})\s*,?\s*(?:page|p\.|folio|f\.)\s*(\d{1,4})"
    r"(?:\s*,?\s*row\s+(\d{1,4}))?\b", re.I,
)
TITLE_PREFIX = re.compile(r"^(?:portrait|port\.?)\s+of\s+", re.I)


def build_graph(snapshot_directory: Path, checkpointer, planner=None):
    def ledger(state):
        return Ledger(snapshot_directory / f"{state['snapshot_id']}.sqlite")

    def intake(state):
        if not any(normalize(state["intake"].get(key, "")) for key in ("title", "artist", "stock", "source_key")):
            return {"status": "NEEDS_INFO"}
        return {"status": "RUNNING"}

    def clarify(state):
        details = interrupt({"kind": "intake", "input_version": state["input_version"]})
        return {
            "intake": {**state["intake"], **details},
            "input_version": state["input_version"] + 1,
        }

    def run_search(state, task):
        start = perf_counter()
        query = task["query"]
        try:
            source = ledger(state)
            if "record" in query:
                record = source.record(query["record"])
                found = [record] if record else []
            else:
                found = source.search_location(**query) if "book" in query else source.search(**query)
        except sqlite3.Error as exc:
            return {
                "status": "ERROR", "error": str(exc),
                "trace": trace(state, "search", outcome="FAILED", elapsed_ms=elapsed_ms(start), **task),
            }
        records = dict(state.get("records", {}))
        new = [record["key"] for record in found if record["key"] not in records]
        for record in found:
            records[record["key"]] = {
                **record, "raw": {
                    field: value for field, value in record["raw"].items()
                    if field.startswith(("Sale Date-", "Entry Date-"))
                    or field in {"Verbatim Notes", "Artist Name 2", "Art. Authority 2", "Present Loc Note"}
                },
            }
        return {
            "records": records, "query_keys": [*state.get("query_keys", []), task["key"]],
            "trace": trace(
                state, "search", outcome="FOUND" if found else "EMPTY",
                returned=[record["key"] for record in found], new=new, elapsed_ms=elapsed_ms(start), **task,
            ),
        }

    def first_search(state):
        request = state["intake"]
        if request.get("source_key"):
            query = {"record": request["source_key"]}
            key = "record:" + request["source_key"]
        elif normalize(request.get("stock", "")):
            query = {"stock": request["stock"], "limit": 50}
            key = f"stock:{normalize(request['stock'])}"
        elif normalize(request.get("title", "")):
            query = {"title": request["title"], "limit": 7}
            key = f"title:{normalize(request['title'])}"
        else:
            query = {"artist": request["artist"], "limit": 7}
            key = f"artist:{normalize(request['artist'])}"
        result = run_search(state, {"query": query, "issue": "INITIAL", "key": key})
        if request.get("source_key") in result.get("records", {}):
            result["focus"] = request["source_key"]
        return result

    def assess(state):
        start = perf_counter()
        groups, events, selected, changes = evaluate(
            state.get("records", {}), state["intake"], state.get("focus"), state.get("rejected", []),
            state.get("groups", []), state.get("events", {}),
        )
        changed = groups != state.get("groups", []) or selected != state.get("selected") or events != state.get("events", {})
        result = {"groups": groups, "events": events, "selected": selected}
        if changed:
            result.update(
                result_version=state["result_version"] + 1,
                verified_version=None,
                trace=trace(state, "assessment", selected=selected, elapsed_ms=elapsed_ms(start), **changes),
            )
        return result

    def plan(state):
        reason = "검색할 추가 단서가 없습니다."
        if state["baseline"]:
            return {"task": {}, "reason": "최초 검색 비교 경로"}
        prior = state.get("trace", [])
        if planner is None and prior and prior[-1]["kind"] == "search" and prior[-1]["issue"] != "INITIAL" and not prior[-1]["new"]:
            return {"task": {}, "reason": "후속 조회에서 새로운 기록을 찾지 못했습니다."}
        if state.get("followups", 0) >= 2:
            return {"task": {}, "reason": "후속 검색 한도에 도달했습니다."}
        if not state.get("records"):
            title = state["intake"].get("title", "").strip()
            artist = state["intake"].get("artist", "")
            subject = TITLE_PREFIX.sub("", title)
            if subject != title and normalize(subject) and normalize(artist) and not state.get("followups"):
                return {"task": {
                    "issue": "IDENTITY_CONFLICT", "key": f"title:{normalize(subject)}:artist:{normalize(artist)}",
                    "query": {"title": subject, "artist": artist, "limit": 20},
                    "decision_reason": "초상화의 인물명과 작가로 장부의 축약 제목을 조회합니다.",
                }}
        candidates = [
            (group, state["records"][group["id"]])
            for group in state.get("groups", [])
            if group["status"] != "SEPARATE"
        ]
        candidates.sort(
            key=lambda item: (item[0]["id"] != state.get("selected"), normalize(item[1]["transaction"]) != "unsold")
        )
        options = {}
        seen = set(state.get("query_keys", []))

        def offer(query, group, record, field, reason, issue="IDENTITY_CONFLICT"):
            key = ":".join(f"{name}:{normalize(value)}" for name, value in query.items())
            if key not in seen and key not in options:
                options[key] = {
                    "issue": issue, "key": key, "query": {**query, "limit": 50 if "stock" in query else 20},
                    "hypothesis": group["id"], "hypothesis_revision": group["revision"],
                    "evidence_record": record["key"], "evidence_field": field, "decision_reason": reason,
                }

        for group, record in candidates[:7]:
            stock = normalize(record["stock"])
            if stock:
                unsold = normalize(record["transaction"]) == "unsold"
                offer({"stock": record["stock"]}, group, record, "Knoedler Number",
                      "같은 재고 번호의 거래 기록을 대조합니다.",
                      "EVENT_AMBIGUITY" if unsold else "IDENTITY_CONFLICT")
        fallback = next(iter(options.values()), {})
        if planner is None:
            return {"task": fallback, "reason": reason}

        evidence = []
        for group, record in candidates[:7]:
            raw = record["raw"]
            notes = raw.get("Verbatim Notes", "")[:1200]
            evidence.append({
                "record": record["key"], "title": record["title"], "artist": record["artist"],
                "authority": record["authority"], "stock": record["stock"],
                "transaction": record["transaction"], "status": group["status"],
                "notes": notes, "attribution_note": raw.get("Present Loc Note", "")[:400],
            })
            for stock in STOCK_REFERENCE.findall(notes):
                offer({"stock": stock}, group, record, "Verbatim Notes", "주석에 인용된 재고 번호를 조회합니다.")
            for book, page, row in PAGE_REFERENCE.findall(notes):
                location = {"book": book, "page": page}
                if row:
                    location["row"] = row
                offer(location, group, record, "Verbatim Notes", "주석에 인용된 재고 장부 위치를 조회합니다.")
            title = record["title"]
            if normalize(title) and normalize(title) != normalize(state["intake"].get("title", "")):
                offer({"title": title}, group, record, "Title", "장부 제목 표기로 일치하는 기록을 찾습니다.")
            for field in ("Art. Authority 2", "Artist Name 2"):
                artist = raw.get(field, "")
                if normalize(artist) and normalize(title):
                    offer({"title": title, "artist": artist}, group, record, field,
                          "장부에 함께 적힌 작가 표기로 귀속을 대조합니다.")

        choices = list(options.values())[:20]
        if not choices:
            return {"task": {}, "reason": reason}
        start = perf_counter()
        try:
            choice, explanation, model = planner.choose(evidence, choices)
        except PlannerUnavailable as exc:
            return {
                "task": fallback, "reason": "모델 사용 실패 후 기본 검색 규칙 적용",
                "trace": trace(state, "planning", outcome="FALLBACK", model=planner.model,
                               reason=str(exc), elapsed_ms=elapsed_ms(start)),
            }
        task = choices[choice] if choice >= 0 else {}
        return {
            "task": task, "reason": explanation or reason,
            "trace": trace(state, "planning", outcome="SELECTED" if task else "STOPPED", model=model,
                           reason=explanation, elapsed_ms=elapsed_ms(start),
                           query=task.get("query"), record=task.get("evidence_record"),
                           field=task.get("evidence_field")),
        }

    def followup(state):
        return {**run_search(state, state["task"]), "followups": state.get("followups", 0) + 1}

    def verify(state):
        start = perf_counter()
        try:
            source = ledger(state)
            for key, claim in state.get("events", {}).items():
                issue = verify_event(source.record(key), claim)
                if issue:
                    return {
                        "status": "REVIEW_PENDING", "verified_version": None,
                        "reason": "사건의 출처 또는 원본 값이 일치하지 않습니다.",
                        "trace": trace(
                            state, "verification", result_version=state["result_version"],
                            issue=issue, record=key, elapsed_ms=elapsed_ms(start),
                        ),
                    }
        except sqlite3.Error as exc:
            return {"status": "ERROR", "error": str(exc)}
        year = state["intake"].get("year")
        if year:
            matching = {group["id"] for group in state["groups"] if group["status"] != "SEPARATE"}
            dated = (claim for claim in state["events"].values() if claim["group"] in matching)
            if not any(
                str(year) in (claim["date"][:4], claim.get("return_evidence", {}).get("date", "")[:4])
                for claim in dated
            ):
                reason = f"Knoedler 장부에서 {year}년의 해당 작품 사건을 확인하지 못했습니다."
                return {
                    "status": "HOLD", "verified_version": None, "reason": reason,
                    "trace": trace(state, "verification", outcome="NO_PERIOD_EVIDENCE",
                                   reason=reason, elapsed_ms=elapsed_ms(start)),
                }
        return {
            "status": "REVIEW_PENDING", "verified_version": state["result_version"],
            "trace": trace(state, "verification", result_version=state["result_version"], elapsed_ms=elapsed_ms(start)),
        }

    def review(state):
        value = interrupt({"kind": "review", "result_version": state["result_version"]})
        action = value["action"]
        previous = state.get("reviews", {})
        result = {
            "reviews": {**previous, value["review_id"]: value},
            "trace": trace(state, "review", action=action, target=value.get("target"), reason=value.get("reason")),
        }
        if action == "focus":
            return {**result, "status": "RUNNING", "focus": value["target"], "followups": 0}
        if action == "reject":
            return {
                **result, "status": "RUNNING", "followups": 0,
                "rejected": [*state.get("rejected", []), value["target"]],
            }
        return {**result, "status": "REVIEWED" if action == "approve" else "HOLD", "reason": value["reason"]}

    graph = StateGraph(Investigation)
    for node in (intake, clarify, first_search, assess, plan, followup, verify, review):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", lambda s: s["status"], {"NEEDS_INFO": "clarify", "RUNNING": "first_search"})
    graph.add_edge("clarify", "intake")
    for node in ("first_search", "followup"):
        graph.add_conditional_edges(node, lambda s: s["status"] == "ERROR", {True: END, False: "assess"})
    graph.add_edge("assess", "plan")
    graph.add_conditional_edges("plan", lambda s: bool(s["task"]), {True: "followup", False: "verify"})
    graph.add_conditional_edges("verify", lambda s: s["status"] == "REVIEW_PENDING", {True: "review", False: END})
    graph.add_conditional_edges("review", lambda s: s["status"] == "RUNNING", {True: "assess", False: END})
    return graph.compile(checkpointer=checkpointer)
