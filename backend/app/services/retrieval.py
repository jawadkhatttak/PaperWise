"""Hybrid retrieval: FAISS cosine similarity combined with BM25 keyword search."""
import hashlib
import json
import logging
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from app.services.embeddings import Embedder
from app.services.text import tokens

log = logging.getLogger(__name__)

RRF_K = 60


@dataclass
class Document:
    id: int
    text: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Hit:
    id: int
    score: float  # fused rank score, only meaningful for ordering
    dense: float  # cosine similarity
    keyword: float  # share of the query's content words present in the document


def _fingerprint(model: str, documents: list[Document]) -> str:
    digest = hashlib.sha256(model.encode())
    for doc in documents:
        digest.update(f"{doc.id}\x00{doc.text}\x01".encode())
    return digest.hexdigest()


class HybridIndex:
    """An in-memory index over a small corpus, persisted to disk to avoid re-embedding."""

    def __init__(
        self,
        documents: list[Document],
        embedder: Embedder,
        directory: Path | None = None,
        name: str = "index",
        reranker: Callable[[str, list[str]], list[float]] | None = None,
    ) -> None:
        self.documents = documents
        self.embedder = embedder
        self.reranker = reranker
        self._by_id = {d.id: i for i, d in enumerate(documents)}
        self._tokens = [tokens(d.text) for d in documents]
        self._bm25 = BM25Okapi([t or ["_"] for t in self._tokens]) if documents else None
        self._faiss = self._load_or_build(directory, name)

    def _load_or_build(self, directory: Path | None, name: str) -> faiss.Index | None:
        if not self.documents:
            return None
        fingerprint = _fingerprint(self.embedder.name, self.documents)
        if directory:
            index_path, meta_path = directory / f"{name}.faiss", directory / f"{name}.json"
            if index_path.exists() and meta_path.exists():
                if json.loads(meta_path.read_text())["fingerprint"] == fingerprint:
                    # Deserialise from bytes: FAISS cannot open some non-ASCII Windows paths.
                    return faiss.deserialize_index(np.frombuffer(index_path.read_bytes(), dtype="uint8"))
        log.info("Embedding %d documents for the '%s' index", len(self.documents), name)
        vectors = self.embedder.encode([d.text for d in self.documents])
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        if directory:
            directory.mkdir(parents=True, exist_ok=True)
            # Write to a temporary file and rename, so a reader never sees half a file.
            for path, content in (
                (index_path, faiss.serialize_index(index).tobytes()),
                (meta_path, json.dumps({"fingerprint": fingerprint, "model": self.embedder.name,
                                        "count": len(self.documents)}).encode()),
            ):
                temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
                temporary.write_bytes(content)
                os.replace(temporary, path)
        return index

    def __len__(self) -> int:
        return len(self.documents)

    def __contains__(self, doc_id: int) -> bool:
        return doc_id in self._by_id

    def words(self, doc_id: int) -> set[str]:
        return set(self._tokens[self._by_id[doc_id]])

    def vector(self, doc_id: int) -> np.ndarray:
        return self._faiss.reconstruct(self._by_id[doc_id])

    def search(
        self,
        query: str,
        k: int = 5,
        where: Callable[[dict[str, Any]], bool] | None = None,
        mode: str = "hybrid",
        candidates: int = 40,
    ) -> list[Hit]:
        """``mode`` is 'hybrid', 'dense' or 'keyword'; the single modes exist for evaluation."""
        if not self.documents or not query.strip():
            return []
        allowed = [i for i, d in enumerate(self.documents) if where is None or where(d.meta)]
        if not allowed:
            return []
        allowed_set = set(allowed)

        similarities, order = self._faiss.search(self.embedder.encode_query(query)[None, :], len(self.documents))
        dense = {int(i): float(s) for i, s in zip(order[0], similarities[0]) if int(i) in allowed_set}
        query_tokens = tokens(query)
        scores = self._bm25.get_scores(query_tokens) if query_tokens else np.zeros(len(self.documents))
        sparse = sorted((i for i in allowed if scores[i] > 0), key=lambda i: -scores[i])

        fused: dict[int, float] = {}
        if mode in ("hybrid", "dense"):
            for rank, i in enumerate(sorted(dense, key=lambda i: -dense[i])[:candidates]):
                fused[i] = fused.get(i, 0) + 1 / (RRF_K + rank + 1)
        if mode in ("hybrid", "keyword"):
            for rank, i in enumerate(sparse[:candidates]):
                fused[i] = fused.get(i, 0) + 1 / (RRF_K + rank + 1)
        ranked = sorted(fused, key=lambda i: (-fused[i], -dense.get(i, 0)))

        if self.reranker and mode == "hybrid" and ranked:
            head = ranked[: max(k * 3, 15)]
            reranked = self.reranker(query, [self.documents[i].text for i in head])
            ranked = [i for _, i in sorted(zip(reranked, head), key=lambda pair: -pair[0])]

        wanted = set(query_tokens)
        return [
            Hit(
                id=self.documents[i].id,
                score=fused.get(i, 0.0),
                dense=dense.get(i, 0.0),
                keyword=len(wanted & set(self._tokens[i])) / len(wanted) if wanted else 0.0,
            )
            for i in ranked[:k]
        ]


def cross_encoder_reranker(model_name: str) -> Callable[[str, list[str]], list[float]]:
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(model_name, device="cpu")
    lock = threading.Lock()

    def rerank(query: str, passages: list[str]) -> list[float]:
        with lock:
            return [float(s) for s in model.predict([(query, p) for p in passages], show_progress_bar=False)]

    return rerank
