"""Sentence-transformer embeddings (BGE small by default)."""
import logging
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.core.config import get_settings

log = logging.getLogger(__name__)

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray:
        """Unit-length vectors for passages, shape (len(texts), dim)."""
        ...

    def encode_query(self, text: str) -> np.ndarray:
        ...


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        try:
            # Use the cached model without touching the network when possible.
            self._model = SentenceTransformer(model_name, device="cpu", local_files_only=True)
        except Exception:
            log.info("Downloading embedding model %s (first run only)", model_name)
            self._model = SentenceTransformer(model_name, device="cpu")
        self.name = model_name
        self._prefix = BGE_QUERY_PREFIX if "bge" in model_name.lower() else ""

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._model.get_embedding_dimension()), dtype="float32")
        vectors = self._model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype="float32")

    def encode_query(self, text: str) -> np.ndarray:
        return self.encode([self._prefix + text])[0]


@lru_cache
def get_embedder() -> Embedder:
    return SentenceTransformerEmbedder(get_settings().embedding_model)
