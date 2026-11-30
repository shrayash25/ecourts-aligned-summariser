"""Embedders (R6). Both give 768-dim, L2-normalised vectors so the schema never changes.

hashing      offline, deterministic, no download. Matches on shared words only; used for
             tests and quick dev runs.
bge-base-en  BAAI/bge-base-en-v1.5. Needs `uv sync --extra models` (PyTorch + ~0.4 GB of
             weights, downloaded on first use).

Queries and documents are embedded differently: bge models expect an instruction prefix on
short search queries.
"""

import hashlib
import itertools
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from ecourts_rag.config import EMBEDDING_DIM
from ecourts_rag.text import STOPWORDS, word_tokens

Vectors = NDArray[np.float32]


class Embedder(Protocol):
    name: str

    def embed_documents(self, texts: list[str]) -> Vectors: ...

    def embed_query(self, text: str) -> Vectors: ...


class HashingEmbedder:
    name = "hashing-v2"  # v2: stopwords ignored, so similarity reflects content words

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim

    def _features(self, text: str) -> list[str]:
        toks = [t.lower() for t in word_tokens(text) if t.lower() not in STOPWORDS]
        return toks + [f"{a} {b}" for a, b in itertools.pairwise(toks)]

    def embed_documents(self, texts: list[str]) -> Vectors:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            for feat in self._features(text):
                h = int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "big")
                out[i, h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            norm = float(np.linalg.norm(out[i]))
            if norm > 0:
                out[i] /= norm
        return out

    def embed_query(self, text: str) -> Vectors:
        return self.embed_documents([text])[0]


class BgeBaseEnEmbedder:  # pragma: no cover - needs the models extra and a model download
    name = "bge-base-en-v1.5"
    QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

    def __init__(self) -> None:
        try:
            from sentence_transformers import (  # pyright: ignore[reportMissingImports]
                SentenceTransformer,
            )
        except ImportError as e:
            raise RuntimeError("bge-base-en needs the models extra: uv sync --extra models") from e
        self._model = SentenceTransformer("BAAI/bge-base-en-v1.5")

    def embed_documents(self, texts: list[str]) -> Vectors:
        vecs = self._model.encode(texts, normalize_embeddings=True, batch_size=32)
        return np.asarray(vecs, dtype=np.float32)

    def embed_query(self, text: str) -> Vectors:
        return self.embed_documents([self.QUERY_PREFIX + text])[0]


def get_embedder(name: str) -> Embedder:
    if name == "hashing":
        return HashingEmbedder()
    if name == "bge-base-en":
        return BgeBaseEnEmbedder()
    raise ValueError(f"unknown embedder: {name}")
