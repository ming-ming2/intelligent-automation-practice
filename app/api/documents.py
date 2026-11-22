import json
from collections import defaultdict
from typing import Any

from fastapi import APIRouter

from app.config import settings
from app.rag.retriever import vector_store

router = APIRouter(tags=["documents"])

SOURCE_KEYS = ("document_id", "title", "source_type", "publisher", "source_url", "version", "retrieved_at")


@router.get("/documents")
def documents() -> list[dict[str, Any]]:
    """적재된 공식 문서와 조각. 조각은 ChromaDB에 저장된 그대로(부칙 제외, 조문 제목 포함)다."""
    sources = json.loads((settings.official_docs_dir / "sources.json").read_text(encoding="utf-8"))
    stored = vector_store().get(include=["documents", "metadatas"])
    chunks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for content, meta in zip(stored["documents"], stored["metadatas"]):
        chunks[meta["document_id"]].append(
            {
                "chunk_id": meta["chunk_id"],
                "chunk_index": meta["chunk_index"],
                "section": meta["section"],
                "content": content,
            }
        )
    return [
        {
            **{key: source[key] for key in SOURCE_KEYS},
            "chunks": sorted(chunks[source["document_id"]], key=lambda chunk: chunk["chunk_index"]),
        }
        for source in sources
    ]
