"""R18: abstain when the retrieved evidence is weak.

Evidence is weak when no retrieved chunk matched the question's keywords and the best vector
similarity is below a threshold. The threshold depends on the embedder and must be
calibrated on the real corpus with the unanswerable test questions (R32).
"""

from ecourts_rag.retrieval.search import RetrievedChunk


def evidence_is_weak(chunks: list[RetrievedChunk], min_similarity: float) -> bool:
    if not chunks:
        return True
    if any(c.keyword_rank is not None for c in chunks):
        return False
    best = max((c.similarity for c in chunks if c.similarity is not None), default=0.0)
    return best < min_similarity
