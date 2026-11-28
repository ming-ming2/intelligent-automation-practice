"""RAG 검색기: BM25(한국어 글자 bigram) + (선택) OpenAI 임베딩 하이브리드.

문서마다 access 메타데이터가 붙어 있다.
- public   : 판례, 법령, 고객용 FAQ  → 고객 답변 생성에 사용 가능
- internal : 로펌 내부 사건 메모      → 변호사 브리프에만 사용 (고객 답변 생성기에 전달하지 않음)
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache

from rank_bm25 import BM25Okapi

from . import config

log = logging.getLogger(__name__)


@dataclass
class Doc:
    id: str
    field: str
    source_type: str          # precedent | statute | faq | memo
    access: str               # public | internal
    title: str
    text: str
    meta: dict = field(default_factory=dict)

    def citation(self) -> str:
        if self.source_type == "precedent":
            return f"{self.meta.get('case_no')} ({self.title})"
        if self.source_type == "statute":
            return f"{self.meta.get('law')} {self.meta.get('article')} ({self.title})"
        return self.title

    def to_dict(self, score: float | None = None, relevance: float | None = None) -> dict:
        d = {
            "id": self.id, "field": self.field, "source_type": self.source_type,
            "access": self.access, "title": self.title, "citation": self.citation(),
            "text": self.text, "source": self.meta.get("source", ""),
        }
        # numpy float → 파이썬 float (체크포인터 직렬화용)
        if score is not None:
            d["score"] = round(float(score), 3)
        if relevance is not None:
            d["relevance"] = round(float(relevance), 3)
        return d


# ---------------------------------------------------------------- 코퍼스 로드
def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_corpus() -> list[Doc]:
    docs: list[Doc] = []
    precs = _load_json(config.PUBLIC_DIR / "precedents.json")
    extra = config.PUBLIC_DIR / "precedents_extra.json"   # scripts/fetch_precedents.py 결과(있으면 추가)
    if extra.exists():
        precs += _load_json(extra)
    for p in precs:
        docs.append(Doc(p["id"], p["field"], "precedent", "public", p["title"], p["summary"],
                        {"case_no": p["case_no"], "date": p["date"], "source": p["source"],
                         "index_extra": f"키워드: {', '.join(p['keywords'])}. 관련 조문: {', '.join(p['statutes'])}"}))
    for s in _load_json(config.PUBLIC_DIR / "statutes.json"):
        docs.append(Doc(s["id"], s["field"], "statute", "public", s["title"], s["summary"],
                        {"law": s["law"], "article": s["article"], "index_extra": "키워드: " + ", ".join(s["keywords"])}))
    for q in _load_json(config.PUBLIC_DIR / "faq.json"):
        docs.append(Doc(q["id"], q["field"], "faq", "public", q["title"], q["summary"],
                        {"index_extra": "키워드: " + ", ".join(q["keywords"])}))
    for m in _load_json(config.INTERNAL_DIR / "case_memos.json"):
        text = f"{m['summary']} 전략: {m['strategy']}"
        docs.append(Doc(m["id"], m["field"], "memo", "internal", m["title"], text,
                        {"outcome": m["outcome"], "index_extra": "키워드: " + ", ".join(m["keywords"])}))
    return docs


# ---------------------------------------------------------------- 토크나이저
_word_re = re.compile(r"[가-힣]+|[A-Za-z]+|\d+")


def tokenize(text: str) -> list[str]:
    toks: list[str] = []
    for w in _word_re.findall(text.lower()):
        toks.append(w)
        if re.match(r"[가-힣]", w) and len(w) >= 2:
            toks.extend(w[i:i + 2] for i in range(len(w) - 1))
    return toks


def _bigrams(term: str) -> set[str]:
    term = re.sub(r"\s+", "", term.lower())
    if len(term) < 2:
        return {term}
    return {term[i:i + 2] for i in range(len(term) - 1)}


def term_coverage(terms: list[str], doc_text: str) -> float:
    """질의 키워드 중 문서에 등장하는 비율(0~1). 글자 bigram 70% 이상 겹치면 등장으로 본다.
    BM25 점수는 상대적이라 '검색 품질 판단'에는 이 절대 점수를 함께 쓴다."""
    terms = [t for t in terms if t.strip()]
    if not terms:
        return 0.0
    dbg = _bigrams(doc_text)
    hit = 0.0
    for t in terms:
        if t.lower() in doc_text.lower():
            hit += 1
            continue
        tb = _bigrams(t)
        ratio = len(tb & dbg) / max(1, len(tb))
        if ratio >= 0.7:
            hit += ratio
    return hit / len(terms)


# ---------------------------------------------------------------- 임베딩 (선택)
def _embed_texts(texts: list[str]) -> list[list[float]]:
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(model=config.OPENAI_EMBED_MODEL).embed_documents(texts)


def _embed_query(text: str) -> list[float]:
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(model=config.OPENAI_EMBED_MODEL).embed_query(text)


def _cos(a, b) -> float:
    num = sum(x * y for x, y in zip(a, b))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(y * y for y in b))
    return num / (da * db) if da and db else 0.0


class HybridRetriever:
    def __init__(self, docs: list[Doc]):
        self.docs = docs
        self.index_texts = [f"{d.title} {d.citation()} {d.text} {d.meta.get('index_extra', '')}" for d in docs]
        self.bm25 = BM25Okapi([tokenize(t) for t in self.index_texts])
        self.vectors: list[list[float]] | None = None
        if config.OPENAI_API_KEY and not config.FORCE_OFFLINE:   # 실제 키가 있을 때만 임베딩 사용
            self._load_or_build_vectors()

    # 임베딩은 문서 해시 기준으로 캐시해서 재실행 비용을 줄인다
    def _load_or_build_vectors(self):
        try:
            config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
            digest = hashlib.md5("".join(self.index_texts).encode()).hexdigest()[:12]
            path = config.CACHE_DIR / f"emb_{config.OPENAI_EMBED_MODEL}_{digest}.json"
            if path.exists():
                self.vectors = json.loads(path.read_text())
            else:
                self.vectors = _embed_texts(self.index_texts)
                path.write_text(json.dumps(self.vectors))
        except Exception as e:
            log.warning("임베딩 생성 실패, BM25 단독 검색으로 진행: %s", e)
            self.vectors = None

    def search(self, query: str, terms: list[str], *, field: str | None = None,
               access: str = "public", source_types: tuple[str, ...] | None = None,
               k: int = 5) -> list[dict]:
        bm = self.bm25.get_scores(tokenize(query + " " + " ".join(terms)))
        qv = None
        if self.vectors is not None:
            try:
                qv = _embed_query(query)
            except Exception as e:
                log.warning("질의 임베딩 실패: %s", e)
        cand = []
        for i, d in enumerate(self.docs):
            if d.access != access:
                continue
            if source_types and d.source_type not in source_types:
                continue
            cand.append(i)
        if not cand:
            return []
        max_bm = max(bm[i] for i in cand) or 1.0
        results = []
        for i in cand:
            d = self.docs[i]
            cov = term_coverage(terms, self.index_texts[i])
            sim = _cos(qv, self.vectors[i]) if qv is not None else None
            relevance = cov if sim is None else 0.5 * cov + 0.5 * max(0.0, (sim - 0.2) / 0.6)
            score = 0.5 * (bm[i] / max_bm) + 0.5 * relevance
            if field and d.field == field:
                score += 0.15            # 같은 분야 가산점
            elif field and d.field not in (field, "general"):
                score -= 0.15            # 다른 분야 감점(소프트 필터)
                relevance *= 0.6
            results.append((score, min(1.0, relevance), d))
        results.sort(key=lambda x: x[0], reverse=True)
        return [d.to_dict(score=s, relevance=r) for s, r, d in results[:k] if s > 0]


@lru_cache(maxsize=1)
def get_retriever() -> HybridRetriever:
    return HybridRetriever(load_corpus())
