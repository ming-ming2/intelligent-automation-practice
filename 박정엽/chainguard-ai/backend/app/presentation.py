"""Supplementary Korean reading notes; never replace retrieved source evidence.

Notes are editorial, not certified translations or live LLM output. A chunk-level
SHA-256 binding prevents stale notes appearing on changed or unrelated text.
"""
import hashlib
import json
from .config import DATA

TITLES = {
    "ofac-guidance": "가상자산 업계의 제재 준수 지침",
    "fincen-advisory": "가상자산 불법 이용 유형과 의심거래 확인 지표",
}
NOTES_PATH = DATA / "korean_notes.json"
NOTES = json.loads(NOTES_PATH.read_text()) if NOTES_PATH.exists() else {}


def localize_evidence(evidence):
    result = dict(evidence)
    for field in ("summary_ko", "summary_kind", "summary_label"):
        result.pop(field, None)
    result["title_ko"] = TITLES.get(evidence.get("document_id"), "")
    result["jurisdiction_ko"] = {"US reference": "미국 지침 · 국내 적용 별도 검토", "International guidance": "국제 참고 지침"}.get(evidence.get("jurisdiction"), evidence.get("jurisdiction", ""))
    note = NOTES.get(evidence["id"])
    if isinstance(note, dict) and note.get("text_sha256") == hashlib.sha256(evidence["text"].encode()).hexdigest():
        result["summary_ko"] = note["summary"]
        result["summary_kind"] = "editorial_korean_note"
        result["summary_label"] = "한국어 편집 요약 · 공식 번역 아님"
    return result


def localize_case(payload):
    # Enrich a response copy; do not rewrite saved judgments or checkpoint facts.
    result = dict(payload)
    for field in ("evidence", "all_evidence"):
        if field in payload:
            result[field] = [localize_evidence(e) for e in payload[field]]
    if "report" in payload:
        result["report"] = {**payload["report"], "evidence": [localize_evidence(e) for e in payload["report"].get("evidence", [])]}
    return result
