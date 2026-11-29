"""Real Chroma retrieval; local lexical hashing or OpenAI semantic embeddings.

Hashing is deliberately labelled lexical and never presented as an LLM model.
"""
import hashlib
import json
import math
import re
from collections import Counter
import chromadb
from chromadb.config import Settings
from openai import OpenAI
from .config import OPENAI_KEY, SNAPSHOTS

STOP = {"the", "a", "an", "and", "of", "to", "in", "for", "is", "on", "or", "that", "as", "with", "by", "be", "are", "from", "this", "it", "at", "may", "can"}
GLOSSARY = {"반복": "repeated transactions frequency pattern", "출금": "withdrawal transfers", "상대방": "counterparty address transaction history", "제재": "sanctions screening address", "거래": "transactions", "목적": "purpose business explanation source funds", "고객": "customer due diligence", "분산": "multiple addresses transfers", "급속": "rapid successive transactions", "자금": "funds source", "추가": "risk based review"}


def tokens(text):
    return [t for t in re.findall(r"[a-z]{2,}", text.lower()) if t not in STOP]


def lexical_vector(text):
    vec = [0.0] * 1024
    for token, count in Counter(tokens(text)).items():
        index = int(hashlib.sha256(token.encode()).hexdigest()[:8], 16) % len(vec)
        vec[index] += 1 + math.log(count)
    norm = math.sqrt(sum(x * x for x in vec)) or 1
    return [x / norm for x in vec]


class Knowledge:
    def __init__(self, directory, api_key=OPENAI_KEY):
        self.key = api_key
        self.client = OpenAI(api_key=api_key, timeout=45, max_retries=1) if api_key else None
        self.mode = "OpenAI semantic embeddings" if api_key else "Local lexical hashing (no semantic model)"
        self.chroma = chromadb.PersistentClient(path=str(directory), settings=Settings(anonymized_telemetry=False))
        self.collection = self.chroma.get_or_create_collection("guidance-openai-v1" if api_key else "guidance-lexical-v1", metadata={"hnsw:space": "cosine"}, embedding_function=None)
        path = SNAPSHOTS / "documents.json"
        self.chunks = json.loads(path.read_text()) if path.exists() else []
        saved = self.collection.get(include=["metadatas"])
        existing = dict(zip(saved["ids"], saved["metadatas"]))
        pending = [c for c in self.chunks if c["id"] not in existing or existing[c["id"]].get("content_hash") != c["content_hash"]]
        for offset in range(0, len(pending), 64):
            batch = pending[offset:offset + 64]
            self.collection.upsert(ids=[c["id"] for c in batch], documents=[c["text"] for c in batch],
                                   embeddings=self.embed([c["text"] for c in batch]),
                                   metadatas=[{k: v for k, v in c.items() if k not in ("id", "text")} for c in batch])

    def embed(self, texts):
        if self.client:
            result = self.client.embeddings.create(model="text-embedding-3-small", input=texts)
            return [item.embedding for item in result.data]
        return [lexical_vector(t) for t in texts]

    def search(self, query, top_k=5):
        if not self.collection.count():
            return []
        translated = query + " " + " ".join(v for k, v in GLOSSARY.items() if k in query)
        query_terms = set(tokens(translated))
        if not query_terms and not self.client:
            return []
        result = self.collection.query(query_embeddings=self.embed([translated]), n_results=min(top_k, self.collection.count()), include=["documents", "metadatas", "distances"])
        rows = []
        for i, chunk_id in enumerate(result["ids"][0]):
            text = result["documents"][0][i]
            overlap = len(query_terms & set(tokens(text))) / max(1, len(query_terms))
            if not self.client and overlap < 0.12:
                continue
            rows.append({"id": chunk_id, "text": text, **result["metadatas"][0][i],
                         "similarity": round(1 - result["distances"][0][i], 3),
                         "lexical_coverage": round(overlap, 3)})
        return rows

    def describe(self):
        path = SNAPSHOTS / "document_manifest.json"
        return {"retrieval_mode": self.mode, "chunk_count": self.collection.count(),
                "documents": json.loads(path.read_text()) if path.exists() else []}
