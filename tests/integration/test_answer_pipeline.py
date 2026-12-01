import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine

from ecourts_rag.answer.service import AnswerService
from ecourts_rag.etl.embedder import HashingEmbedder
from ecourts_rag.etl.pipeline import run_etl
from ecourts_rag.llm.client import LLMClient
from ecourts_rag.llm.pg_cache import PgCache
from ecourts_rag.retrieval.search import Retriever

pytestmark = pytest.mark.integration


def test_pg_cache_round_trip_and_duplicate_put(engine: Engine):
    cache = PgCache(engine)
    assert cache.get("k") is None
    cache.put("k", "m", "first")
    cache.put("k", "m", "second")  # a race between two writers must not fail
    assert cache.get("k") == "first"


def test_question_to_cited_answer_with_stub_provider(
    engine: Engine, good_cases: Path, embedder: HashingEmbedder
):
    run_etl(engine, good_cases, embedder, min_words=40, max_words=350)
    retriever = Retriever(engine, embedder)

    calls: list[httpx.Request] = []

    def provider(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        user = json.loads(request.content)["messages"][1]["content"]
        # Cite the first excerpt the prompt actually contains, like a well-behaved model.
        first_id = user.split('<excerpt id="', 1)[1].split('"', 1)[0]
        content = json.dumps(
            {
                "status": "answered",
                "sentences": [{"text": "Bail was granted.", "citations": [first_id]}],
            }
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    def make_llm() -> LLMClient:
        return LLMClient(
            base_url="https://llm.example/v1",
            api_key="k",
            model="stub",
            cache=PgCache(engine),
            transport=httpx.MockTransport(provider),
            sleep=lambda _: None,
        )

    service = AnswerService(retriever, make_llm(), top_k=4)
    a = service.answer("Why was bail granted to the appellant?")
    assert a.status == "answered"
    (cite,) = a.citations
    assert cite.case_id == "FX-001" and cite.source_url.endswith("/FX-001")
    assert a.sentences[0].citations == [cite.chunk_id]

    # Same question again: served from the Postgres cache, no provider call (R39).
    AnswerService(retriever, make_llm(), top_k=4).answer("Why was bail granted to the appellant?")
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("question", "weak"),
    [
        ("Why was bail granted to the appellant?", False),
        ("Does an unregistered agreement to sell transfer ownership?", False),
        # Unrelated, but it has content words: the model decides (it returns "insufficient").
        ("What is the boiling point of water at sea level?", False),
        # Nothing to search on at all: stopped here, no LLM call.
        ("what is the", True),
    ],
)
def test_default_threshold_stops_only_an_empty_search(
    engine: Engine, good_cases: Path, embedder: HashingEmbedder, question: str, weak: bool
):
    from ecourts_rag.config import Settings
    from ecourts_rag.guardrails.evidence import evidence_is_weak

    run_etl(engine, good_cases, embedder, min_words=40, max_words=350)
    chunks = Retriever(engine, embedder).search(question, top_k=8)
    default = Settings(_env_file=None).guard_min_similarity  # type: ignore[call-arg]
    assert evidence_is_weak(chunks, default) is weak, [
        (c.chunk_id, c.keyword_rank, c.similarity) for c in chunks[:3]
    ]


def test_single_case_question_with_nothing_to_search_uses_the_case_overview(
    engine: Engine, good_cases: Path, embedder: HashingEmbedder
):
    """'What is this about?' has only stopwords, so search finds nothing (R18). With a case
    chosen, the model gets that judgment's opening and closing chunks instead. Without a
    case, it still abstains and the model is never called."""
    from ecourts_rag.retrieval.search import Filters

    run_etl(engine, good_cases, embedder, min_words=40, max_words=350)
    retriever = Retriever(engine, embedder)

    overview = retriever.case_overview("FX-001", top_k=3)
    assert overview and {c.case_id for c in overview} == {"FX-001"}
    assert [c.para_from for c in overview] == sorted(c.para_from for c in overview)
    all_chunks = retriever.case_overview("FX-001", top_k=100)
    assert overview[0].chunk_id == all_chunks[0].chunk_id  # starts at the opening
    assert overview[-1].chunk_id == all_chunks[-1].chunk_id  # ends at the decision
    assert retriever.case_overview("NO-SUCH-CASE") == []

    prompts: list[str] = []

    def provider(request: httpx.Request) -> httpx.Response:
        user = json.loads(request.content)["messages"][1]["content"]
        prompts.append(user)
        first_id = user.split('<excerpt id="', 1)[1].split('"', 1)[0]
        content = json.dumps(
            {
                "status": "answered",
                "sentences": [{"text": "Bail was granted.", "citations": [first_id]}],
            }
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    llm = LLMClient(
        base_url="https://llm.example/v1",
        api_key="k",
        model="stub",
        cache=PgCache(engine),
        transport=httpx.MockTransport(provider),
        sleep=lambda _: None,
    )
    service = AnswerService(retriever, llm, top_k=4)

    assert service.answer("what is this about?").status == "abstained"
    assert prompts == []  # no case chosen: R18 still stops it before the model

    a = service.answer("what is this about?", filters=Filters(case_id="FX-001"))
    assert a.status == "answered", a.notes
    assert len(prompts) == 1
    assert f'<excerpt id="{all_chunks[0].chunk_id}"' in prompts[0]
    overview_ids = a.trace["overview"]
    assert isinstance(overview_ids, list) and overview_ids[0] == all_chunks[0].chunk_id
