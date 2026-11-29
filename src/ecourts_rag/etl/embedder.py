"""Embedders (R6). Both give 1024-dim, L2-normalised vectors so the schema never changes.

hashing  offline, deterministic, no download. Matches on shared words only; used for tests
         and quick dev runs. Not cross-lingual.
bge-m3   BAAI/bge-m3, multilingual. Needs `uv sync --extra models` (PyTorch + ~2.3 GB weights).
"""

import hashlib
import itertools
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from ecourts_rag.config import EMBEDDING_DIM
from ecourts_rag.text import word_tokens

Vectors = NDArray[np.float32]


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> Vectors: ...


class HashingEmbedder:
    name = "hashing-v1"

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim

    def _features(self, text: str) -> list[str]:
        toks = [t.lower() for t in word_tokens(text)]
        return toks + [f"{a} {b}" for a, b in itertools.pairwise(toks)]

    def embed(self, texts: list[str]) -> Vectors:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            for feat in self._features(text):
                h = int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "big")
                out[i, h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            norm = float(np.linalg.norm(out[i]))
            if norm > 0:
                out[i] /= norm
        return out


class BgeM3Embedder:
    name = "bge-m3"

    def __init__(self) -> None:
        try:
            from sentence_transformers import (  # pyright: ignore[reportMissingImports]
                SentenceTransformer,
            )
        except ImportError as e:  # pragma: no cover - depends on optional extra
            raise RuntimeError("bge-m3 needs the models extra: uv sync --extra models") from e
        self._model = SentenceTransformer("BAAI/bge-m3")

    def embed(self, texts: list[str]) -> Vectors:  # pragma: no cover - needs model download
        vecs = self._model.encode(texts, normalize_embeddings=True, batch_size=16)
        return np.asarray(vecs, dtype=np.float32)


def get_embedder(name: str) -> Embedder:
    if name == "hashing":
        return HashingEmbedder()
    if name == "bge-m3":
        return BgeM3Embedder()
    raise ValueError(f"unknown embedder: {name}")
