from pathlib import Path

import pytest
from sqlalchemy import Engine

from ecourts_rag.etl.embedder import HashingEmbedder
from ecourts_rag.etl.pipeline import run_etl
from ecourts_rag.retrieval.search import Filters, Retriever

pytestmark = pytest.mark.integration


@pytest.fixture
def retriever(engine: Engine, good_cases: Path, embedder: HashingEmbedder) -> Retriever:
    run_etl(engine, good_cases, embedder, min_words=40, max_words=350)
    return Retriever(engine, embedder, candidates=50)


def _covers(chunk_ids: list[str], case_id: str, n: int) -> bool:
    for cid in chunk_ids:
        case, rng = cid.split("#p")
        lo, _, hi = rng.partition("-")
        if case == case_id and int(lo) <= n <= int(hi or lo):
            return True
    return False


@pytest.mark.parametrize(
    ("question", "case_id", "paragraph"),
    [
        ("Why was bail granted after nine months in custody?", "FX-001", 5),
        ("Does an unregistered agreement to sell transfer ownership of a house?", "FX-002", 4),
        ("What refund was ordered for the defective washing machine?", "FX-003", 5),
        ("Which precedent on personal liberty did the appellant rely on?", "FX-001", 3),
        ("How much compensation did the commission award?", "FX-003", 5),
    ],
)
def test_probe_finds_paragraph_in_top_5(
    retriever: Retriever, question: str, case_id: str, paragraph: int
):
    ids = [r.chunk_id for r in retriever.search(question, top_k=5)]
    assert _covers(ids, case_id, paragraph), ids


def test_single_case_mode_only_returns_that_case(retriever: Retriever):
    results = retriever.search("bail custody refund sale deed", filters=Filters(case_id="FX-002"))
    assert results and {r.case_id for r in results} == {"FX-002"}


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (Filters(case_type="consumer"), {"FX-003"}),
        (Filters(language="hi"), {"FX-003"}),
        (Filters(outcome="dismissed"), {"FX-002"}),
        (Filters(year_from=2024), {"FX-001", "FX-003"}),
        (Filters(year_to=2023), {"FX-002"}),
        (Filters(court="Consumer Commission"), {"FX-003"}),
    ],
)
def test_filters(retriever: Retriever, filters: Filters, expected: set[str]):
    results = retriever.search("the court ordered refund bail sale", filters=filters, top_k=50)
    assert {r.case_id for r in results} == expected


def test_result_fields_are_traceable(retriever: Retriever):
    (top,) = retriever.search("washing machine refund", top_k=1)
    assert top.case_id == "FX-003"
    assert top.case_title == "Sunita Rao v. Bright Appliances Ltd."
    assert top.chunk_id.startswith("FX-003#p")
    assert top.is_translation  # FX-003 metadata: machine translation from Hindi
    assert f"[{top.para_from}]" in top.text


def test_english_case_is_not_marked_as_translation(retriever: Retriever):
    (top,) = retriever.search("registered sale deed agreement to sell", top_k=1)
    assert top.case_id == "FX-002" and not top.is_translation


def test_keyword_search_uses_english_stemming(retriever: Retriever):
    # "refunded" only matches "refund" after stemming.
    kw = retriever._keyword_ids  # pyright: ignore[reportPrivateUsage]
    from sqlalchemy.orm import Session

    with Session(retriever.engine) as s:
        ids = kw(s, "refunded", [])
    assert any(i.startswith("FX-003#") for i in ids)


def test_question_with_no_content_words_returns_nothing(retriever: Retriever):
    # No keywords, and the hashing embedder ignores stopwords, so the query vector is zero.
    # Its cosine similarity is NaN; returning arbitrary chunks would slip past R18.
    assert retriever.search("what is the", top_k=3) == []


def test_unknown_case_returns_nothing(retriever: Retriever):
    assert retriever.search("bail", filters=Filters(case_id="NOPE")) == []


def test_party_names_from_the_title_find_the_case(engine, good_cases, embedder):
    """Judgment text says "the appellant"; the party names are in the title. A question that
    names the parties must still reach that case through the keyword index."""
    from sqlalchemy import select, update
    from sqlalchemy.orm import Session

    from ecourts_rag.etl.pipeline import run_etl
    from ecourts_rag.store.models import Case, Chunk

    run_etl(engine, good_cases, embedder, min_words=40, max_words=350)
    with Session(engine) as s:
        # The ETL stores the case title with every chunk.
        pairs = s.execute(select(Chunk.context, Case.title).join(Case)).all()
        assert pairs and all(ctx == title for ctx, title in pairs)
        case_id = s.scalars(select(Case.case_id).order_by(Case.case_id)).first()
        assert case_id
        # A name that appears nowhere in any judgment text, only in this case's title.
        s.execute(
            update(Case).where(Case.case_id == case_id).values(title="Zorawarkin v. Quillfeather")
        )
        s.execute(
            update(Chunk)
            .where(Chunk.case_id == case_id)
            .values(context="Zorawarkin v. Quillfeather")
        )
        s.commit()
    hits = Retriever(engine, embedder).search(
        "what happened in zorawarkin vs quillfeather?", top_k=3
    )
    assert hits and all(c.case_id == case_id for c in hits)
    assert all(c.keyword_rank is not None for c in hits)
