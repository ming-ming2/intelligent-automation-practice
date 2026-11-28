"""국가법령정보센터 Open API 로 실제 판례를 추가 수집해 RAG 코퍼스를 확장한다.

준비: https://open.law.go.kr 에서 Open API 사용 신청 → OC 값(가입 이메일 @ 앞부분)을 .env 의 LAW_GO_KR_OC 에 입력
실행: python scripts/fetch_precedents.py --per-query 10
결과: data/public/precedents_extra.json (retriever 가 자동으로 함께 로드)

※ API 응답 필드명은 국가법령정보센터 가이드(판례 목록/본문 조회) 기준이며,
  필드가 바뀌었을 수 있어 방어적으로 파싱한다. 최초 실행 후 결과 파일을 꼭 확인할 것.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import config  # noqa: E402

SEARCH_URL = "https://www.law.go.kr/DRF/lawSearch.do"
DETAIL_URL = "https://www.law.go.kr/DRF/lawService.do"

QUERIES = {
    "labor": ["부당해고", "임금체불", "퇴직금", "해고예고", "근로자성"],
    "lease": ["임대차보증금", "대항력", "우선변제권", "임차권등기"],
    "family": ["재판상 이혼", "재산분할", "양육권"],
    "inheritance": ["유류분", "상속포기", "한정승인"],
    "criminal": ["사기 편취", "명예훼손 공연성", "모욕"],
    "traffic": ["교통사고 과실상계", "일실수입"],
    "contract": ["계약금 해제", "대여금"],
}


def _clean(s: str | None) -> str:
    return re.sub(r"<[^>]+>|\s+", " ", s or "").strip()


def search(oc: str, query: str, n: int) -> list[dict]:
    r = requests.get(SEARCH_URL, params={"OC": oc, "target": "prec", "type": "JSON", "query": query,
                                         "display": n, "search": 2}, timeout=20)
    r.raise_for_status()
    data = r.json().get("PrecSearch", {})
    items = data.get("prec", [])
    return items if isinstance(items, list) else [items]


def detail(oc: str, prec_id: str) -> dict:
    r = requests.get(DETAIL_URL, params={"OC": oc, "target": "prec", "ID": prec_id, "type": "JSON"}, timeout=20)
    r.raise_for_status()
    return r.json().get("PrecService", {})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-query", type=int, default=10)
    args = ap.parse_args()
    oc = os.getenv("LAW_GO_KR_OC")
    if not oc:
        sys.exit("LAW_GO_KR_OC 가 설정되지 않았습니다 (.env 확인)")

    existing = {p["case_no"] for p in json.loads((config.PUBLIC_DIR / "precedents.json").read_text(encoding="utf-8"))}
    out, seen = [], set()
    for field, qs in QUERIES.items():
        for q in qs:
            try:
                hits = search(oc, q, args.per_query)
            except Exception as e:
                print(f"[skip] {q}: {e}")
                continue
            for h in hits:
                pid = str(h.get("판례일련번호", ""))
                case_no = f"{h.get('법원명', '')} {h.get('사건번호', '')}".strip()
                if not pid or pid in seen or case_no in existing:
                    continue
                seen.add(pid)
                try:
                    d = detail(oc, pid)
                except Exception as e:
                    print(f"[skip] {pid}: {e}")
                    continue
                summary = _clean(d.get("판결요지")) or _clean(d.get("판시사항"))
                if not summary:
                    continue
                out.append({
                    "id": f"X-{field[:3].upper()}-{pid}", "field": field, "case_no": case_no,
                    "date": h.get("선고일자", ""), "title": _clean(h.get("사건명")) or q,
                    "summary": summary[:900], "keywords": [q], "statutes": [_clean(d.get("참조조문"))[:120]],
                    "source": f"https://www.law.go.kr/LSW/precInfoP.do?precSeq={pid}",
                })
                time.sleep(0.2)
            print(f"{field}/{q}: 누적 {len(out)}건")
    path = config.PUBLIC_DIR / "precedents_extra.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {path} ({len(out)}건)")


if __name__ == "__main__":
    main()
