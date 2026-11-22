from functools import cache
from typing import TypedDict

from langchain_chroma import Chroma

from app.config import settings
from app.llm import embeddings

COLLECTION = "official_docs"


class RetrievedDoc(TypedDict):
    chunk_id: str
    document_id: str
    title: str
    source_type: str
    publisher: str
    source_url: str
    section: str
    version: str
    retrieved_at: str
    content: str
    score: float
    query: str


class SearchHit(TypedDict):
    chunk_id: str
    rank: int
    score: float


class QuerySearch(TypedDict):
    query: str
    embedding: list[float]
    hits: list[SearchHit]


@cache
def vector_store() -> Chroma:
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=embeddings(),
        persist_directory=str(settings.chroma_dir),
        collection_metadata={"hnsw:space": "cosine"},
    )


def search(queries: list[str], top_k: int = settings.retrieval_top_k) -> tuple[list[RetrievedDoc], list[QuerySearch]]:
    found: list[RetrievedDoc] = []
    searches: list[QuerySearch] = []
    for query in queries:
        vector = embeddings().embed_query(query)
        matches = vector_store().similarity_search_by_vector_with_relevance_scores(vector, k=top_k)
        hits: list[SearchHit] = []
        for rank, (document, distance) in enumerate(matches, start=1):
            meta = document.metadata
            score = round(1 - distance, 3)
            hits.append({"chunk_id": meta["chunk_id"], "rank": rank, "score": score})
            found.append(
                {
                    "chunk_id": meta["chunk_id"],
                    "document_id": meta["document_id"],
                    "title": meta["title"],
                    "source_type": meta["source_type"],
                    "publisher": meta["publisher"],
                    "source_url": meta["source_url"],
                    "section": meta["section"],
                    "version": meta["version"],
                    "retrieved_at": meta["retrieved_at"],
                    "content": document.page_content,
                    "score": score,
                    "query": query,
                }
            )
        searches.append({"query": query, "embedding": vector, "hits": hits})
    return merge(found), searches


def merge(*groups: list[RetrievedDoc]) -> list[RetrievedDoc]:
    """같은 발췌문은 점수가 가장 높은 결과만 유지하고, 전체 결과를 점수 내림차순으로 정렬한다."""
    best: dict[str, RetrievedDoc] = {}
    for doc in (doc for group in groups for doc in group):
        current = best.get(doc["chunk_id"])
        if current is None or doc["score"] > current["score"]:
            best[doc["chunk_id"]] = doc
    return sorted(best.values(), key=lambda doc: doc["score"], reverse=True)
