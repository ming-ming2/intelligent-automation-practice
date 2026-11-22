from hashlib import sha256
from threading import Lock
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException

from app.api.case_store import CaseNotFound, case_store
from app.config import settings
from app.privacy import redact_identifiers
from app.rag.retriever import vector_store

router = APIRouter(tags=["embedding-space"])
projection_lock = Lock()
cached_projection = None


def normalized(rows):
    lengths = np.linalg.norm(rows, axis=1, keepdims=True)
    return rows / np.where(lengths > 0, lengths, 1)


def projection():
    """Fit PCA to the indexed document vectors and cache the fit by corpus contents."""
    global cached_projection
    with projection_lock:
        store = vector_store()
        stored = store.get(include=["embeddings", "metadatas", "documents"])
        if not stored["ids"]:
            return None
        order = sorted(range(len(stored["ids"])), key=lambda index: stored["ids"][index])
        rows = np.asarray(stored["embeddings"], dtype=np.float64)[order]
        metadata = [stored["metadatas"][index] for index in order]
        documents = [stored["documents"][index] for index in order]
        digest = sha256(rows.tobytes() + repr((metadata, documents)).encode()).digest()
        if cached_projection is not None and cached_projection[0] == digest:
            return cached_projection

        unit = normalized(rows)
        center = unit.mean(axis=0)
        centered = unit - center
        _, singular, axes = np.linalg.svd(centered, full_matrices=False)
        basis = axes[:3].T
        # Give the principal axes a repeatable sign for the same corpus.
        basis *= np.where(basis[np.abs(basis).argmax(axis=0), np.arange(basis.shape[1])] < 0, -1, 1)
        coords = centered @ basis
        variance = float(np.square(singular).sum())
        explained = float(np.square(singular[:3]).sum() / variance) if variance else 0
        points = [
            {
                **{key: meta[key] for key in ("chunk_id", "document_id", "title", "section")},
                "excerpt": body[:220],
                "position": position(coords_row),
            }
            for meta, body, coords_row in zip(metadata, documents, coords)
        ]
        cached_projection = (digest, center, basis, {"points": points, "explained_variance": explained})
        return cached_projection


def position(coords) -> list[float]:
    return [*coords.tolist(), *([0.0] * (3 - len(coords)))]


@router.get("/embedding-space")
def embedding_space() -> dict[str, Any]:
    fit = projection()
    return fit[3] if fit else {"points": [], "explained_variance": 0}


@router.get("/cases/{case_id}/retrieval-space")
def retrieval_space(case_id: str) -> dict[str, Any]:
    try:
        state = case_store().state(case_id)
    except CaseNotFound as error:
        raise HTTPException(status_code=404, detail="사례를 찾을 수 없습니다.") from error

    fit = projection()
    assessments = {item["round"]: item for item in state.get("evidence_rounds", [])}
    rounds = []
    carried_ids: list[str] = []
    for entry in state.get("retrieval_rounds", []):
        queries = []
        for item in entry["queries"]:
            vector = np.asarray(item["embedding"], dtype=np.float64)
            coords = None
            if fit and entry["model"] == settings.openai_embedding_model and vector.shape == fit[1].shape:
                coords = position((normalized(vector[None, :])[0] - fit[1]) @ fit[2])
            queries.append({"query": item["query"], "hits": item["hits"], "position": coords})
        assessment = assessments.get(entry["round"])
        if assessment is not None:
            if "candidate_chunk_ids" not in assessment:
                # Older round records can be reconstructed from this round's hits and the prior accepted evidence.
                hits = (hit["chunk_id"] for query in queries for hit in query["hits"])
                assessment = {**assessment, "candidate_chunk_ids": list(dict.fromkeys([*carried_ids, *hits]))}
            carried_ids = assessment["relevant_chunk_ids"]
        rounds.append({"round": entry["round"], "queries": queries, "assessment": assessment})

    legacy = not rounds and bool(state.get("retrieved_docs"))
    if legacy:
        queries_by_text: dict[str, list] = {}
        for doc in state["retrieved_docs"]:
            query = redact_identifiers(doc.get("query") or "저장된 검색 결과")
            queries_by_text.setdefault(query, []).append(
                {"chunk_id": doc["chunk_id"], "rank": None, "score": doc["score"]}
            )
        rounds.append({
            "round": None,
            "queries": [{"query": query, "hits": hits, "position": None} for query, hits in queries_by_text.items()],
            "assessment": state.get("evidence_assessment"),
        })
    report = state.get("final_report") or state.get("draft_report") or {}
    return {
        "rounds": rounds,
        "legacy": legacy,
        "cited": sorted({
            chunk_id for item in report.get("guidance", []) for chunk_id in item.get("chunk_ids", [])
        }),
        "report_status": "final" if state.get("final_report") else "draft" if report else None,
    }
