"""R18: abstain, without an LLM call, when retrieval found no evidence.

Evidence is weak when no retrieved chunk matched the question's keywords and the best vector
similarity is at or below a threshold. The default threshold is 0: only an empty search stops
the question here, and the model decides whether the excerpts answer it (it may return
"insufficient"). A higher threshold saves calls on unrelated questions, at the cost of
refusing some fair ones; calibrate it on the unanswerable test questions (R32).
"""

import math

from ecourts_rag.retrieval.search import RetrievedChunk


def evidence_is_weak(chunks: list[RetrievedChunk], min_similarity: float) -> bool:
    if not chunks:
        return True
    if any(c.keyword_rank is not None for c in chunks):
        return False
    # NaN never counts as evidence: `NaN < threshold` is False and would pass the check.
    sims = [
        c.similarity for c in chunks if c.similarity is not None and math.isfinite(c.similarity)
    ]
    best = max(sims, default=0.0)
    return best <= min_similarity
