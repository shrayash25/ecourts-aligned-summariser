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
