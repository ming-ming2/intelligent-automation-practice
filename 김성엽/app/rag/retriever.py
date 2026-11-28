"""Dense, BM25 and RRF hybrid retrieval over the same document chunks."""
import json
import re
from functools import cache
from app.config import DATA, settings
from app.io import read_jsonl, sha256
from app.llm import embeddings


def tokenize(text):
    # Preserve API names/version/error strings AND their parts for exact-match retrieval.
    terms = re.findall(r'[\w]+(?:[.:-][\w]+)*', text.casefold())
    return [piece for term in terms for piece in dict.fromkeys([term, *re.split(r'[.:-]', term)]) if piece]


def rrf(rankings, k=60):
    scores = {}
    for ranking in rankings:
        for i, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] = scores.get(item, 0) + 1 / (k + i)
    return sorted(scores, key=lambda key: (-scores[key], key)), scores


def diversify(ranking, by_id, top_k, max_per_document=2):
    """Cap chunks per parent document, preserving the existing RRF ordering.

    A zero cap disables diversification for baseline comparisons.
    Do not relax the cap silently if the candidate pool is too narrow.
    """
    if top_k < 1 or max_per_document < 0:
        raise ValueError('top_k must be positive and max_per_document nonnegative')
    counts, selected = {}, []
    for key in dict.fromkeys(ranking):
        parent = by_id[key]['document_id']
        if max_per_document and counts.get(parent, 0) >= max_per_document:
            continue
        selected.append(key)
        counts[parent] = counts.get(parent, 0) + 1
        if len(selected) == top_k:
            break
    return selected


class Retriever:
    def __init__(self):
        from rank_bm25 import BM25Okapi
        from langchain_chroma import Chroma
        m = json.loads((DATA / 'index_manifest.json').read_text(encoding='utf-8'))
        if (sha256(DATA / 'chunks.jsonl') != m['chunks_sha256'] or
                sha256(DATA / 'corpus.jsonl') != m['corpus_sha256'] or
                m['embedding_model'] != settings.embedding_model):
            raise RuntimeError('Index snapshot mismatch; rerun python -m app.rag.ingest')
        self.rows = read_jsonl(DATA / 'chunks.jsonl')
        self.by_id = {c['chunk_id']: c for c in self.rows}
        self.tokens = [tokenize(c['title'] + '\n' + c['content']) for c in self.rows]
        self.bm25 = BM25Okapi(self.tokens)
        self.store = Chroma(collection_name=m['collection'], persist_directory=str(DATA / 'chroma'),
                            embedding_function=embeddings(), create_collection_if_not_exists=False)
        if set(self.store.get(include=[])['ids']) != set(self.by_id):
            raise RuntimeError('Chroma and lexical snapshots have different chunk IDs')

    def search(self, query, mode='hybrid', top_k=None, max_per_document=2):
        if mode not in ('dense', 'sparse', 'hybrid'):
            raise ValueError('mode must be dense/sparse/hybrid')
        top_k = settings.top_k if top_k is None else top_k
        if top_k < 1 or max_per_document < 0:
            raise ValueError('top_k must be positive and max_per_document nonnegative')
        limit = min(len(self.rows), max(top_k, settings.candidate_k))
        dense, sparse = [], []
        if mode != 'sparse':
            dense = [d.metadata['chunk_id'] for d, _ in self.store.similarity_search_with_score(query, k=limit)]
        if mode != 'dense':
            q = tokenize(query)
            scores = self.bm25.get_scores(q)
            # Only lexical-overlap candidates (BM25 scores may be negative for very common terms).
            qset = set(q)
            matches = [i for i,tokens in enumerate(self.tokens) if qset.intersection(tokens)]
            sparse = [self.rows[i]['chunk_id'] for i in sorted(matches, key=lambda i: (-scores[i], i))[:limit]]
        ranking, scores = rrf([dense, sparse])
        return [{**self.by_id[key], 'score': scores[key], 'query': query, 'search_mode': mode}
                for key in diversify(ranking, self.by_id, top_k, max_per_document)]

@cache
def _retriever_for_snapshot(snapshot):
    return Retriever()


def index_snapshot():
    return sha256(DATA / 'index_manifest.json')


def get_retriever():
    return _retriever_for_snapshot(index_snapshot())
