import csv
import io
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

from arttrace.app import create_app
from arttrace.domain import event, verify_event
from arttrace.ledger import FIELDS, Ledger, ingest
from arttrace.planner import OpenAIPlanner


FIXTURES = [
    ("K-1", "1", "15", "1", "A. One", "Art Test", "02", "Unsold"),
    ("K-1", "2", "16", "1", "B. Two", "Art Test", "03", "Sold"),
    ("K-3", "2", "16", "2", "A. One", "Art Test", "02", "Sold"),
]


def submit_review(client, state, review_id, action, target=None):
    values = {
        "checkpoint_id": state["checkpoint_id"], "result_version": state["result_version"],
        "review_id": review_id, "action": action, "target": target, "reason": "Reviewed source record",
    }
    return client.post(f"/api/cases/{state['case_id']}/review", json=values)


def test_repeated_getty_id_keeps_distinct_rows(tmp_path):
    path = tmp_path / "ledger.csv"
    fields = tuple(FIELDS.values())
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        for record_id, book, page, row, artist, title, stock, transaction in FIXTURES:
            writer.writerow({
                "PI Record No.": record_id, "Stock Book No.": book, "Page Number": page, "Row Number": row,
                "Artist Name 1": artist, "Title": title, "Knoedler Number": stock, "Transaction": transaction,
            })
    directory = tmp_path / "snapshots"
    identifier = ingest(path, directory)
    ledger = Ledger(directory / f"{identifier}.sqlite")
    assert ledger.metadata["records"] == 3
    assert ledger.record("K-1:1:15:1")["artist"] == "A. One"
    assert ledger.record("K-1:2:16:1")["artist"] == "B. Two"
    assert [row["key"] for row in ledger.search_location("2", "16", "1")] == ["K-1:2:16:1"]
    assert {item["record_id"] for item in ledger.search(stock="02")} == {"K-1", "K-3"}
    record = ledger.record("K-1:1:15:1")
    claim = event(record, "group-1", 1)
    assert verify_event(record, claim) is None
    assert verify_event(None, claim) == "MISSING_SOURCE"
    assert verify_event(record, {**claim, "kind": "SOLD_RECORDED"}) == "UNSUPPORTED_CLAIM"
    with TestClient(create_app(tmp_path, identifier)) as client:
        incomplete = client.post("/api/cases", json={}).json()
        assert incomplete["status"] == "NEEDS_INFO"
        complete = client.post(
            f"/api/cases/{incomplete['case_id']}/clarify", json={"stock": "02"},
        ).json()
        assert complete["status"] == "REVIEW_PENDING"
        assert complete["input_version"] == 2


@pytest.mark.skipif(not Path(".arttrace/knoedler.csv").is_file(), reason="Getty CSV not downloaded")
def test_actual_search_and_checkpoint_recovery(tmp_path):
    identifier = ingest(Path(".arttrace/knoedler.csv"), tmp_path / "snapshots")
    request = {"title": "The Coming Storm", "artist": "Charles Jacque"}
    unsold = "K-20338:6:5:46"
    sold = "K-21869:6:23:26"
    with TestClient(create_app(tmp_path, identifier)) as client:
        catalog = client.get("/api/catalog").json()
        assert catalog["total"] == 842
        assert len(catalog["items"]) == 24
        second = client.get("/api/catalog", params={"page": 2}).json()
        assert not ({row["id"] for row in catalog["items"]} & {row["id"] for row in second["items"]})
        images = client.get("/api/catalog", params={"images": True}).json()
        last = client.get(f"/api/catalog/{images['items'][-1]['id']}", params={"images": True}).json()
        following = last["navigation"]["next"]
        assert following["page"] == 2
        next_entry = client.get(f"/api/catalog/{following['id']}", params={"images": True}).json()
        assert next_entry["navigation"]["previous"]["id"] == last["id"]
        assert next_entry["navigation"]["position"] == images["page_size"] + 1
        assert next_entry["navigation"]["total"] == images["total"]
        source_only = client.get("/api/catalog", params={"source_links": True}).json()
        assert all(row["published"]["image_source"] and not row["published"].get("image")
                   for row in source_only["items"])
        if source_only["items"]:
            identifier_with_source = source_only["items"][0]["id"]
            entry_with_source = client.get(f"/api/catalog/{identifier_with_source}", params={"source_links": True}).json()
            assert entry_with_source["navigation"]["total"] == source_only["total"]
        institutional = client.get("/api/catalog", params={
            "q": "15.882", "institution": "Museum of Fine Arts Boston",
        }).json()
        assert institutional["total"] == 1
        item = client.get(f"/api/catalog/{institutional['items'][0]['id']}").json()
        exact = client.get(f"/api/catalog/{item['id']}", params={"q": "15.882"}).json()
        assert exact["navigation"] == {"position": 1, "total": 1, "page": 1, "previous": None, "next": None}
        evidence = item["records"][0]
        new_case = {"catalog_ref": item["id"], "source_key": evidence["key"]}
        assert client.post("/api/cases", json={**new_case, "source_key": "unlinked"}).status_code == 422
        investigation = client.post("/api/cases", json=new_case).json()
        assert investigation["trace"][0]["returned"] == [evidence["key"]]
        assert investigation["intake"]["catalog_ref"] == item["id"]
        assert investigation["intake"]["title"] == "Cottages"
        assert investigation["selected"] == evidence["key"]
        assert client.get("/api/catalog", params={"q": "Prayer in the Mosque"}).json()["total"] >= 1
        chicago = client.get("/api/catalog", params={"images": True, "q": "The Herring Net"}).json()
        assert chicago["total"] == 1
        assert chicago["items"][0]["accession"] == "1937.1039"
        assert chicago["items"][0]["published"]["image"] == "/artworks/chicago-1937.1039-thumb.jpg"
        assert client.get(chicago["items"][0]["published"]["image"]).headers["content-type"] == "image/jpeg"
        for institution, accession, title in (
            ("National Gallery of Art", "1937.1.101", "Miss Eleanor Urquhart"),
            ("Metropolitan Museum of Art", "03.30", "The Abduction of Rebecca"),
            ("Metropolitan Museum of Art", "14.40.811.", "The Ferryman"),
            ("Cleveland Museum of Art", "1960.81", "Water Lilies (Agapanthus)"),
        ):
            results = client.get("/api/catalog", params={
                "images": True, "institution": institution, "q": title,
            }).json()
            artwork = next(row for row in results["items"] if row["accession"] == accession)
            published = artwork["published"]
            assert published["title"] == title
            assert published["image_rights"] == "CC0 1.0"
            assert published["image"] != published["full_image"]
            for field in ("image", "full_image"):
                response = client.get(published[field])
                assert response.status_code == 200
                assert response.headers["content-type"] == "image/jpeg"
                assert response.content.startswith(b"\xff\xd8")
        st_louis = client.get("/api/catalog", params={
            "images": True, "institution": "Saint Louis Art Museum", "q": "134:1956",
        }).json()["items"][0]["published"]
        assert st_louis["title"] == "Water Lilies"
        assert st_louis["image_rights"] == "Public Domain"
        assert st_louis["source"] == "https://www.slam.org/collection/objects/1930/"
        assert st_louis["image_source"].startswith("https://commons.wikimedia.org/wiki/File:")
        frick = client.get("/api/catalog", params={
            "images": True, "institution": "The Frick Collection", "q": "1896.1.32",
        }).json()["items"][0]["published"]
        assert frick["source_name"] == "Wikidata 작품 기록"
        assert frick["source"].startswith("https://www.wikidata.org/entity/")
        portrait = client.post("/api/cases", json={
            "title": "Portrait of Mrs. Fitzherbert", "artist": "Thomas Gainsborough",
        }).json()
        assert portrait["trace"][0]["outcome"] == "EMPTY"
        assert {"K-11243", "K-20239", "K-20331"} <= {record["record_id"] for record in portrait["records"].values()}
        assert portrait["selected"] is None
        gap = client.post("/api/cases", json={
            "title": "Priere dans la Mosquee", "artist": "Jean Leon Gerome", "year": 1887,
        }).json()
        assert gap["status"] == "HOLD"
        assert gap["verified_version"] is None
        assert gap["trace"][-1]["outcome"] == "NO_PERIOD_EVIDENCE"
        assert "K-20643:2:76:2" in gap["events"]

        sargent = client.post("/api/cases", json={
            "title": "Pomegranate Tree", "artist": "John Singer Sargent",
        }).json()
        claim = sargent["events"]["K-37742:11:209:34"]
        assert claim["date"] == "1968-02-14"
        assert claim["return_evidence"]["date"] == "1967-06-01"
        assert "Verbatim Notes" in claim["return_evidence"]["fields"]
        baseline = client.post("/api/cases", json={**request, "baseline": True}).json()
        assert unsold in baseline["records"]
        assert sold not in baseline["records"]
        response = client.post("/api/cases", json=request)
        assert response.status_code == 201
        investigation = response.json()
        assert investigation["trace"][0]["returned"] == baseline["trace"][0]["returned"]
        assert any(sold in line.get("new", []) and line["query"]["stock"] == "12705" for line in investigation["trace"])
        assert investigation["events"][sold]["kind"] == "SOLD_RECORDED"
        assert investigation["events"][unsold]["kind"] == "UNSOLD_RECORDED"
        endpoint = f"/api/cases/{investigation['case_id']}"
        source = client.get(f"{endpoint}/records/{sold}").json()
        assert source["raw"]["Transaction"] == "Sold"
        assert source["archive_url"] == "https://hdl.handle.net/10020/2012m54_fl4155992"
        replay = client.get(f"{endpoint}/replay").json()
        assert replay["checkpoint_id"] == investigation["checkpoint_id"]
        assert [frame["entry"] for frame in replay["frames"]] == investigation["trace"]
        assert all(frame["entry"]["elapsed_ms"] >= 0 for frame in replay["frames"])
        assert sold not in replay["frames"][0]["record_keys"]
        discovered = next(index for index, frame in enumerate(replay["frames"]) if sold in frame["entry"].get("new", []))
        assert sold in replay["frames"][discovered]["record_keys"]
        assert sold not in replay["frames"][discovered]["events"]
        assert replay["frames"][discovered + 1]["changes"]["added"] == [sold]
        assert client.get("/api/cases/unknown/replay").status_code == 404

    with TestClient(create_app(tmp_path, identifier)) as client:
        assert client.get(f"/api/cases/{investigation['case_id']}").json()["checkpoint_id"] == investigation["checkpoint_id"]
        response = submit_review(client, investigation, "choose-1", "focus", unsold)
        assert response.status_code == 200
        focused = response.json()
        changes = [entry for entry in focused["trace"] if entry["kind"] == "assessment"][-1]
        assert set(changes["recalculated"]) == {unsold, sold}
        assert "K-13922:5:118:35" in changes["reused"]
        assert submit_review(client, investigation, "stale", "approve").status_code == 409
        corrected = submit_review(client, focused, "reject-1", "reject", sold).json()
        assert corrected["selected"] == unsold
        assert sold not in corrected["events"]
        changes = [entry for entry in corrected["trace"] if entry["kind"] == "assessment"][-1]
        assert sold in changes["retired"]
        assert "K-13922:5:118:35" in changes["reused"]
        replay = client.get(f"{endpoint}/replay").json()["frames"]
        removal = next(frame for frame in replay if sold in frame["changes"]["removed"])
        assert removal["entry"]["kind"] == "assessment"
        assert unsold in removal["events"]
        response = submit_review(client, corrected, "review-2", "approve")
        assert response.json()["status"] == "REVIEWED"
        assert submit_review(client, corrected, "review-2", "approve").json()["status"] == "REVIEWED"


@pytest.mark.skipif(not Path(".arttrace/knoedler.csv").is_file(), reason="Getty CSV not downloaded")
def test_planner_selects_grounded_lookup_and_records_provider_failure(tmp_path, monkeypatch):
    identifier = ingest(Path(".arttrace/knoedler.csv"), tmp_path / "snapshots")
    request = {"title": "The Coming Storm", "artist": "Charles Jacque"}

    def respond(http_request, timeout):
        payload = json.loads(http_request.data)
        assert timeout == 18 and payload["store"] is False
        prompt = json.loads(payload["input"])
        options = prompt["options"]
        lookup = next((i for i, option in enumerate(options) if option["query"].get("stock") == "12705"), -1)
        if lookup >= 0:
            assert any(row["record"].startswith("K-20338:") for row in prompt["evidence"])
        body = {"choice": lookup, "reason": "Compare the cited stock number"}
        return io.StringIO(json.dumps({"status": "completed", "model": "test-model", "output": [{
            "type": "message", "content": [{"type": "output_text", "text": json.dumps(body)}],
        }]}))

    monkeypatch.setattr("arttrace.planner.urlopen", respond)
    with TestClient(create_app(tmp_path, identifier, OpenAIPlanner("test-key", "test-model"))) as client:
        baseline = client.post("/api/cases", json={**request, "baseline": True}).json()
        assert not any(entry["kind"] == "planning" for entry in baseline["trace"])
        state = client.post("/api/cases", json=request).json()
        decision = next(entry for entry in state["trace"] if entry["kind"] == "planning")
        assert decision["outcome"] == "SELECTED"
        assert decision["query"]["stock"] == "12705"
        assert state["events"]["K-21869:6:23:26"]["kind"] == "SOLD_RECORDED"
        frames = client.get(f"/api/cases/{state['case_id']}/replay").json()["frames"]
        assert decision in [frame["entry"] for frame in frames]

        def unavailable(http_request, timeout):
            raise HTTPError(http_request.full_url, 429, "rate limited", {}, None)

        monkeypatch.setattr("arttrace.planner.urlopen", unavailable)
        fallback = client.post("/api/cases", json=request).json()
        assert "K-21869:6:23:26" in fallback["events"]
        assert any(entry.get("outcome") == "FALLBACK" and entry["reason"] == "HTTP 429"
                   for entry in fallback["trace"])
