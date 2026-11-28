"""Run the five provenance acceptance cases against a configured model."""

import json
from pathlib import Path
from shutil import copy2
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient
from arttrace.app import create_app
from arttrace.planner import configured_planner

scenarios = {
    "E2E-01": {"title": "Portrait of Mrs. Fitzherbert", "artist": "Thomas Gainsborough"},
    "E2E-02": {"title": "Pomegranate Tree", "artist": "John Singer Sargent"},
    "E2E-03": {"title": "The Coming Storm", "artist": "Charles Jacque"},
    "E2E-04": {"title": "Priere dans la Mosquee", "artist": "Jean Leon Gerome", "year": 1887},
    "E2E-05": {"stock": "1176", "artist": "Fritz Beinke"},
}

def has(state, record):
    return any(r["record_id"] == record for r in state["records"].values())

checks = {
    "E2E-01": lambda s: all(has(s, r) for r in ("K-11243","K-20239","K-20331")) and not s["selected"],
    "E2E-02": lambda s: s["events"].get("K-37758:11:1:33", {}).get("date") == "1966-04"
        and s["events"].get("K-37742:11:209:34", {}).get("return_evidence", {}).get("date") == "1967-06-01",
    "E2E-03": lambda s: has(s, "K-21869") and any(e["kind"] == "planning" and (e.get("query") or {}).get("stock") == "12705" for e in s["trace"]),
    "E2E-04": lambda s: s["status"] == "HOLD" and has(s, "K-20643") and s["trace"][-1]["outcome"] == "NO_PERIOD_EVIDENCE",
    "E2E-05": lambda s: s["selected"] == "K-1165:3:74:14" and any(
        g["members"] == ["K-377:3:51:7"] and g["status"] == "SEPARATE" for g in s["groups"]),
}

def main():
    store = Path(".arttrace")
    snapshot = (store / "active-snapshot.txt").read_text().strip()
    planner = configured_planner()
    if planner is None:
        raise SystemExit("Set OPENAI_API_KEY before running the live evaluation.")
    folder = store / ("live-eval-" + uuid4().hex[:8])
    (folder / "snapshots").mkdir(parents=True)
    name = snapshot + ".sqlite"
    copy2(store / "snapshots" / name, folder / "snapshots" / name)
    all_passed = True
    with TestClient(create_app(folder, snapshot, planner)) as client:
        for label, query in scenarios.items():
            paths = {}
            for baseline in (True, False):
                start = perf_counter()
                response = client.post("/api/cases", json={**query, "baseline": baseline})
                response.raise_for_status()
                elapsed = round(perf_counter() - start, 2)
                state = response.json()
                frames = client.get(f"/api/cases/{state['case_id']}/replay").json()["frames"]
                assert [f["entry"] for f in frames] == state["trace"]
                tag = "baseline" if baseline else "agent"
                paths[tag] = {
                    "intake": query, "seconds": elapsed, "state": state, "frames": frames,
                }
            base, agent = paths["baseline"]["state"], paths["agent"]["state"]
            assert base["trace"][0]["returned"] == agent["trace"][0]["returned"]
            passed = checks[label](agent) and not any(e.get("outcome") == "FALLBACK" for e in agent["trace"])
            all_passed = all_passed and passed
            paths["functional_checks_passed"] = passed
            (folder / (label + ".json")).write_text(json.dumps(paths, ensure_ascii=False, indent=2), encoding="utf-8")
            summary = {
                "case": label, "passed": passed, "status": agent["status"],
                "baseline": len(base["records"]), "agent": len(agent["records"]),
                "seconds": {k: v["seconds"] for k, v in paths.items() if isinstance(v,dict)},
                "followups": agent.get("followups", 0),
                "plans": [(e.get("outcome"), e.get("query"), e.get("reason")) for e in agent["trace"] if e["kind"] == "planning"],
            }
            print(ascii(summary), flush=True)
    print(folder)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
