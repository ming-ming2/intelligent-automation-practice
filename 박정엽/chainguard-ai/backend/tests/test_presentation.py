import json
from copy import deepcopy
from app.config import DATA, SNAPSHOTS
from app.presentation import localize_evidence, localize_case


def test_notes_cover_real_chunks_without_replacing_original():
    chunks = json.loads((SNAPSHOTS / "documents.json").read_text())
    for chunk in chunks:
        presented = localize_evidence(chunk)
        assert presented["summary_ko"]
        assert presented["summary_kind"] == "editorial_korean_note"
        assert presented["text"] == chunk["text"]
        assert presented["source_url"] == chunk["source_url"]
        assert presented["page"] == chunk["page"]


def test_changed_source_does_not_receive_stale_summary():
    chunk = json.loads((SNAPSHOTS / "documents.json").read_text())[0]
    changed = {**localize_evidence(chunk), "text": "This is different source content."}
    assert "summary_ko" not in localize_evidence(changed)


def test_legacy_reports_get_reading_notes_without_mutating_saved_data():
    chunk = json.loads((SNAPSHOTS / "documents.json").read_text())[0]
    old = {"evidence": [chunk], "report": {"summary": "기존 판단", "stage": "FINAL", "evidence": [chunk]}}
    baseline = deepcopy(old)
    response = localize_case(old)
    assert response["report"]["evidence"][0]["summary_ko"]
    assert response["report"]["summary"] == "기존 판단"
    assert response["report"]["stage"] == "FINAL"
    assert old == baseline
