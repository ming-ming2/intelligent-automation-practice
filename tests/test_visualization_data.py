from unittest.mock import Mock

from langchain_core.documents import Document

from app.api import embedding_space, public_regions
from app.rag import retriever
from app.services.public_regions import live_counts


def test_search_keeps_per_query_rank_and_reuses_vector(monkeypatch):
    store = Mock()
    embedder = Mock()
    embedder.embed_query.side_effect = [[1.0, 0.0], [0.0, 1.0]]
    metadata = dict.fromkeys(
        ("document_id", "title", "source_type", "publisher", "source_url", "section", "version", "retrieved_at"),
        "",
    )
    first = Document(page_content="First", metadata={**metadata, "chunk_id": "first"})
    second = Document(page_content="Second", metadata={**metadata, "chunk_id": "second"})
    store.similarity_search_by_vector_with_relevance_scores.side_effect = [
        [(first, 0.1), (second, 0.2)], [(second, 0.05)],
    ]
    monkeypatch.setattr(retriever, "vector_store", lambda: store)
    monkeypatch.setattr(retriever, "embeddings", lambda: embedder)

    merged, searches = retriever.search(["first query", "second query"])

    assert [item["chunk_id"] for item in merged] == ["second", "first"]
    assert searches[0]["hits"][1] == {"chunk_id": "second", "rank": 2, "score": 0.8}
    assert searches[1]["embedding"] == [0.0, 1.0]
    assert embedder.embed_query.call_count == 2


def test_region_pages_keep_unknown_and_subtype_counts():
    client = Mock()
    client.fetch_page.side_effect = [
        {"totalCount": 2, "list": [{"occrAdres": "서울시 예시동", "writngTrgetDscd": "062"}]},
        {"totalCount": 2, "list": [{"occrAdres": "", "writngTrgetDscd": "060"}]},
    ]
    counts, received, expected, complete = live_counts(client, "SEARCH", "060")
    assert counts == {"서울특별시": 1, "미상": 1}
    assert (received, expected, complete) == (2, 2, True)
    assert [call.kwargs["page"] for call in client.fetch_page.call_args_list] == [1, 2]


def test_repeated_page_is_partial():
    client = Mock()
    client.fetch_page.return_value = {
        "totalCount": 2,
        "list": [{"occrAdres": "제주시 예시동", "writngTrgetDscd": "010"}],
    }
    counts, received, expected, complete = live_counts(client, "SEARCH", "010")
    assert counts == {"제주특별자치도": 1}
    assert (received, expected, complete) == (1, 2, False)


def test_legacy_case_only_shows_saved_links(monkeypatch):
    case = Mock()
    case.state.return_value = {
        "retrieved_docs": [{"chunk_id": "saved", "query": "신고 절차", "score": 0.4}],
    }
    monkeypatch.setattr(embedding_space, "case_store", lambda: case)
    monkeypatch.setattr(embedding_space, "projection", lambda: None)
    result = embedding_space.retrieval_space("legacy")
    assert result["legacy"] is True
    assert result["rounds"][0]["round"] is None
    query = result["rounds"][0]["queries"][0]
    assert query["position"] is None
    assert query["hits"] == [{"chunk_id": "saved", "rank": None, "score": 0.4}]


def test_retrieval_space_uses_round_candidates_and_keeps_accepted_hits_from_previous_round(monkeypatch):
    def search(round_number, ids):
        return {
            "round": round_number,
            "queries": [{
                "query": str(round_number),
                "embedding": [1.0],
                "hits": [{"chunk_id": cid, "rank": i, "score": 0.5} for i, cid in enumerate(ids, 1)],
            }],
        }

    case = Mock()
    case.state.return_value = {
        "retrieval_rounds": [
            search(1, ["kept", "dropped"]), search(2, ["new"]), search(3, ["latest"]),
        ],
        "evidence_rounds": [
            {"round": 1, "relevant_chunk_ids": ["kept"]},
            {"round": 2, "relevant_chunk_ids": ["new"]},
            {"round": 3, "relevant_chunk_ids": ["latest"], "candidate_chunk_ids": ["latest", "actual"]},
        ],
    }
    monkeypatch.setattr(embedding_space, "case_store", lambda: case)
    monkeypatch.setattr(embedding_space, "projection", lambda: None)

    rounds = embedding_space.retrieval_space("case")["rounds"]
    assert rounds[0]["assessment"]["candidate_chunk_ids"] == ["kept", "dropped"]
    assert rounds[1]["assessment"]["candidate_chunk_ids"] == ["kept", "new"]
    assert rounds[2]["assessment"]["candidate_chunk_ids"] == ["latest", "actual"]


def test_mock_region_endpoint_only_returns_aggregates_and_reuses_cache(monkeypatch):
    monkeypatch.setattr(public_regions.settings, "police_api_mode", "mock")
    monkeypatch.setattr(public_regions.settings, "police_api_mock_result", "normal")
    monkeypatch.setattr(public_regions, "cached", {})
    result = public_regions.regions("ALERT", "010")
    assert result["mock"] is True
    assert result["total"] == 1
    assert len(result["regions"]) == 17
    assert "items" not in result
    assert public_regions.regions("ALERT", "010") == {**result, "cached": True}
