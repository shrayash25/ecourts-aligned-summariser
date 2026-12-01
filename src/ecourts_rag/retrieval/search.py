"""Hybrid retrieval (R11, R12).

1. Keyword: Postgres full-text search ('english' config: stemming and stop words). Query
   words are OR-ed, so a long question still matches.
2. Vector: cosine distance to the chunk embedding.
3. Fusion: reciprocal rank fusion, score = sum(1 / (RRF_K + rank)).
4. Optional reranker over the fused list.

Filters restrict the search to matching cases. A case_id filter is single-case mode.
Vector search is an exact scan; for a corpus of a few hundred judgments this is fast and
more accurate than an approximate index.
"""

import math
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from sqlalchemy import ColumnElement, Engine, and_, func, select
from sqlalchemy.orm import Session

from ecourts_rag.etl.embedder import Embedder
from ecourts_rag.store.models import Case, Chunk
from ecourts_rag.text import STOPWORDS, word_tokens

RRF_K = 60


@dataclass(frozen=True)
class Filters:
    case_id: str | None = None
    court: str | None = None
    case_type: str | None = None
    category: str | None = None
    outcome: str | None = None
    language: str | None = None
    year_from: int | None = None
    year_to: int | None = None


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    case_id: str
    case_title: str
    court: str
    decision_date: date
    source_url: str
    para_from: int
    para_to: int
    text: str
    is_translation: bool  # from case metadata: the text is a translation of the original
    outcome: str  # case outcome from metadata (used by the outcome guardrail, R23)
    score: float
    similarity: float | None  # cosine similarity to the question; None if not a vector hit
    keyword_rank: int | None
    vector_rank: int | None


class Reranker(Protocol):
    def rerank(self, question: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]: ...


# Words that frame a question but say nothing about its subject. Kept out of the keyword
# query only (not the embedder): in an OR-query they match many chunks and bury the words
# that matter, such as party names. Postgres FTS has no IDF to discount them.
QUESTION_FILLER = frozenset(
    [
        "tell",
        "me",
        "explain",
        "describe",
        "summarise",
        "summarize",
        "summary",
        "know",
        "please",
        "give",
        "show",
        "vs",
        "versus",
        "case",
        "cases",
        "judgment",
        "judgement",
    ]
)


def keyword_query(question: str) -> str | None:
    """OR-query of the content words, or None if the question has none."""
    words: list[str] = []
    for tok in word_tokens(question.lower()):
        if (
            len(tok) > 1
            and tok not in STOPWORDS
            and tok not in QUESTION_FILLER
            and tok not in words
        ):
            words.append(tok)
    return " | ".join(words) if words else None


def _filter_clauses(f: Filters) -> list[ColumnElement[bool]]:
    clauses: list[ColumnElement[bool]] = []
    if f.case_id:
        clauses.append(Chunk.case_id == f.case_id)
    if f.court:
        clauses.append(Case.court.ilike(f"%{f.court}%"))
    if f.case_type:
        clauses.append(Case.case_type == f.case_type)
    if f.category:
        clauses.append(Case.category == f.category)
    if f.outcome:
        clauses.append(Case.outcome == f.outcome)
    if f.language:
        clauses.append(Case.language_original == f.language)
    if f.year_from:
        clauses.append(Case.decision_date >= date(f.year_from, 1, 1))
    if f.year_to:
        clauses.append(Case.decision_date <= date(f.year_to, 12, 31))
    return clauses


class Retriever:
    def __init__(
        self,
        engine: Engine,
        embedder: Embedder,
        *,
        candidates: int = 50,
        reranker: Reranker | None = None,
    ) -> None:
        self.engine = engine
        self.embedder = embedder
        self.candidates = candidates
        self.reranker = reranker

    def _keyword_ids(
        self, s: Session, question: str, where: list[ColumnElement[bool]]
    ) -> list[str]:
        q = keyword_query(question)
        if q is None:
            return []
        tsq = func.to_tsquery("english", q)
        rank = func.ts_rank_cd(Chunk.tsv, tsq)
        stmt = (
            select(Chunk.chunk_id)
            .join(Case, Case.case_id == Chunk.case_id)
            .where(and_(Chunk.tsv.op("@@")(tsq), *where))
            .order_by(rank.desc(), Chunk.chunk_id)
            .limit(self.candidates)
        )
        return list(s.scalars(stmt))

    def _vector_hits(
        self, s: Session, question: str, where: list[ColumnElement[bool]]
    ) -> list[tuple[str, float]]:
        """(chunk_id, cosine similarity), best first.

        A question with no content words embeds to the zero vector. Its cosine distance is
        undefined (NaN), and NaN would slip past the weak-evidence check, so it has no hits.
        """
        query = self.embedder.embed_query(question)
        if not query.any():
            return []
        vec = query.tolist()
        dist = Chunk.embedding.cosine_distance(vec)
        stmt = (
            select(Chunk.chunk_id, dist)
            .join(Case, Case.case_id == Chunk.case_id)
            .where(and_(Chunk.embedder == self.embedder.name, *where))
            .order_by(dist, Chunk.chunk_id)
            .limit(self.candidates)
        )
        hits = [(cid, 1.0 - float(d)) for cid, d in s.execute(stmt).all()]
        return [(cid, sim) for cid, sim in hits if math.isfinite(sim)]

    def search(
        self, question: str, *, filters: Filters | None = None, top_k: int = 8
    ) -> list[RetrievedChunk]:
        where = _filter_clauses(filters or Filters())
        with Session(self.engine) as s:
            kw = self._keyword_ids(s, question, where)
            vec_hits = self._vector_hits(s, question, where)
            vec = [cid for cid, _ in vec_hits]

            scores: dict[str, float] = {}
            for ids in (kw, vec):
                for rank, cid in enumerate(ids, start=1):
                    scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K + rank)
            ordered = sorted(scores, key=lambda c: (-scores[c], c))
            keep = ordered[: max(top_k, self.candidates if self.reranker else top_k)]
            if not keep:
                return []

            rows = s.execute(
                select(
                    Chunk,
                    Case.title,
                    Case.court,
                    Case.decision_date,
                    Case.source_url,
                    Case.language_original,
                    Case.outcome,
                )
                .join(Case, Case.case_id == Chunk.case_id)
                .where(Chunk.chunk_id.in_(keep))
            ).all()

        kw_rank = {c: i for i, c in enumerate(kw, start=1)}
        vec_rank = {c: i for i, c in enumerate(vec, start=1)}
        similarity = dict(vec_hits)
        by_id = {
            chunk.chunk_id: RetrievedChunk(
                chunk_id=chunk.chunk_id,
                case_id=chunk.case_id,
                case_title=title,
                court=court,
                decision_date=decided,
                source_url=url,
                para_from=chunk.para_from,
                para_to=chunk.para_to,
                text=chunk.text,
                is_translation=lang != "en",
                outcome=outcome,
                score=scores[chunk.chunk_id],
                similarity=similarity.get(chunk.chunk_id),
                keyword_rank=kw_rank.get(chunk.chunk_id),
                vector_rank=vec_rank.get(chunk.chunk_id),
            )
            for chunk, title, court, decided, url, lang, outcome in rows
        }
        results = [by_id[c] for c in keep if c in by_id]
        if self.reranker:
            results = self.reranker.rerank(question, results)
        return results[:top_k]

    def case_overview(self, case_id: str, *, top_k: int = 8) -> list[RetrievedChunk]:
        """The opening and closing chunks of one judgment, in paragraph order.

        Used in single-case mode when the question has nothing to search on ("summarise
        this"): the facts are usually at the start and the decision at the end.
        """
        with Session(self.engine) as s:
            rows = list(
                s.execute(
                    select(
                        Chunk,
                        Case.title,
                        Case.court,
                        Case.decision_date,
                        Case.source_url,
                        Case.language_original,
                        Case.outcome,
                    )
                    .join(Case, Case.case_id == Chunk.case_id)
                    .where(Chunk.case_id == case_id)
                    .order_by(Chunk.para_from, Chunk.chunk_id)
                ).all()
            )
        if len(rows) > top_k:
            head = (top_k + 1) // 2
            rows = rows[:head] + rows[len(rows) - (top_k - head) :]
        return [
            RetrievedChunk(
                chunk_id=chunk.chunk_id,
                case_id=chunk.case_id,
                case_title=title,
                court=court,
                decision_date=decided,
                source_url=url,
                para_from=chunk.para_from,
                para_to=chunk.para_to,
                text=chunk.text,
                is_translation=lang != "en",
                outcome=outcome,
                score=0.0,
                similarity=None,
                keyword_rank=None,
                vector_rank=None,
            )
            for chunk, title, court, decided, url, lang, outcome in rows
        ]
