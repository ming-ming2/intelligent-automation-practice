"""Knoedler identity and event rules."""

import re
from datetime import date

from .ledger import normalize

TRANSACTIONS = {
    "sold": "SOLD_RECORDED",
    "unsold": "UNSOLD_RECORDED",
    "returned": "RETURN_RECORDED",
}


def author(record):
    return normalize(record["authority"] or record["artist"])


def matches_artist(record, name):
    requested = set(normalize(name).split())
    return not requested or requested <= set(author(record).split())


def same_work(left, right):
    if not all((left["stock"], right["stock"], author(left), author(right))):
        return False
    for field in ("stock", "title"):
        if not normalize(left[field]) or normalize(left[field]) != normalize(right[field]):
            return False
    if author(left) != author(right):
        return False
    return all(
        not (left[field] and right[field]) or normalize(left[field]) == normalize(right[field])
        for field in ("material", "dimensions")
    )


def source_date(raw, prefix):
    parts = [raw.get(f"{prefix} Date-{part}", "").strip() for part in ("Year", "Month", "Day")]
    if not re.fullmatch(r"[0-9]{4}", parts[0]) or int(parts[0]) == 0:
        return ""
    year = int(parts[0])
    if not parts[1].isascii() or not parts[1].isdigit() or not 1 <= int(parts[1]) <= 12:
        return f"{year:04d}"
    month = int(parts[1])
    if parts[2].isascii() and parts[2].isdigit():
        try:
            return date(year, month, int(parts[2])).isoformat()
        except ValueError:
            pass
    return f"{year:04d}-{month:02d}"


def event(record, group, revision):
    transaction = normalize(record["transaction"])
    kind = TRANSACTIONS.get(transaction, "UNKNOWN")
    period = "Sale" if kind in ("SOLD_RECORDED", "RETURN_RECORDED") else "Entry"
    recorded_date = source_date(record["raw"], period)
    claim = {
        "id": record["key"], "group": group, "group_revision": revision, "kind": kind,
        "date": recorded_date, "transaction": record["transaction"],
        "fields": ["Transaction"] + [
            f"{period} Date-{part}" for part in ("Year", "Month", "Day")[:len(recorded_date.split("-"))]
            if recorded_date
        ],
    }
    if kind == "SOLD_RECORDED" and normalize(record["raw"].get("Verbatim Notes", "")) == "return":
        return_date = source_date(record["raw"], "Entry")
        if return_date:
            claim["return_evidence"] = {
                "date": return_date,
                "fields": ["Verbatim Notes", *[
                    f"Entry Date-{part}" for part in ("Year", "Month", "Day")[:len(return_date.split("-"))]
                ]],
            }
    return claim


def verify_event(record, claim):
    if record is None or record["key"] != claim["id"]:
        return "MISSING_SOURCE"
    if event(record, claim["group"], claim["group_revision"]) != claim:
        return "UNSUPPORTED_CLAIM"
    return None


def evaluate(records, intake, focus, rejected, previous_groups, previous_events):
    groups = []
    for key, record in records.items():
        if key in rejected:
            continue
        compatible = [
            group for group in groups
            if all(same_work(record, records[member]) for member in group["members"])
        ]
        if len(compatible) == 1:
            compatible[0]["members"].append(key)
        else:
            groups.append({"id": key, "members": [key]})

    matching = [group for group in groups if matches_artist(records[group["id"]], intake.get("artist", ""))]
    selected = next((group["id"] for group in groups if focus in group["members"]), None)
    if selected is None and len(matching) == 1:
        selected = matching[0]["id"]

    old_groups = {group["id"]: group for group in previous_groups}
    events = {}
    reused, recalculated = [], []
    for group in groups:
        if group["id"] == selected:
            status = "LINKED"
        elif group not in matching:
            status = "SEPARATE"
        else:
            status = "PENDING"
        old = old_groups.get(group["id"], {})
        unchanged = group["members"] == old.get("members") and status == old.get("status")
        group["status"] = status
        group["revision"] = old.get("revision", 0) + int(not unchanged)
        for key in group["members"]:
            candidate = event(records[key], group["id"], group["revision"])
            if unchanged and previous_events.get(key) == candidate:
                events[key] = previous_events[key]
                reused.append(key)
            else:
                events[key] = candidate
                recalculated.append(key)
    retired = [
        key for key, claim in previous_events.items()
        if key not in events or events[key] != claim
    ]
    return groups, events, selected, {
        "reused": reused, "recalculated": recalculated, "retired": retired,
    }
