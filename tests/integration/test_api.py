"""Contract tests for every endpoint (R29), against the test database and a stub LLM."""

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from ecourts_rag.answer.models import DISCLAIMER
from ecourts_rag.answer.service import AnswerService
from ecourts_rag.api.app import AppDeps, create_app
from ecourts_rag.audit import AuditLog
from ecourts_rag.etl.embedder import HashingEmbedder
from ecourts_rag.etl.pipeline import run_etl
from ecourts_rag.guardrails.claims import LexicalClaimChecker
from ecourts_rag.llm.client import LLMClient, NoCache
from ecourts_rag.retrieval.search import Retriever
from ecourts_rag.sessions import SessionStore
from ecourts_rag.store.models import AuditRecord, ChatTurn, Feedback

pytestmark = pytest.mark.integration

Reply = Callable[[str], str | httpx.Response]


def first_excerpt_reply(text: str | None = None) -> Callable[[str], str]:
    """A well-behaved model: one sentence citing the first excerpt in the prompt. With no
    text given, it quotes the excerpt's first sentence, so the claim check can confirm it."""

    def reply(user: str) -> str:
        block = user.split('<excerpt id="', 1)[1]
        first = block.split('"', 1)[0]
        body = block.split(">\n", 1)[1].split("\n</excerpt>", 1)[0]
        quoted = body.split("] ", 1)[1].split(". ")[0].rstrip(".") + "."
        sentence = text or quoted
        return json.dumps(
            {"status": "answered", "sentences": [{"text": sentence, "citations": [first]}]}
        )

    return reply


class Provider:
    """Fake provider. Rewrite calls (R17 follow-ups) are answered like a model would, with a
    standalone question naming the earlier topic, and are logged apart from answer prompts."""

    def __init__(self, reply: Reply) -> None:
        self.reply = reply
        self.prompts: list[str] = []
        self.rewrites: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        user = json.loads(request.content)["messages"][1]["content"]
        if "Follow-up question:" in user:
            self.rewrites.append(user)
            earlier = user.split("Question: ", 1)[1].split("\n", 1)[0]
            follow_up = user.rsplit("Follow-up question: ", 1)[1]
            standalone = f"{follow_up} (about: {earlier})"
            return httpx.Response(200, json={"choices": [{"message": {"content": standalone}}]})
        self.prompts.append(user)
        out = self.reply(user)
        if isinstance(out, httpx.Response):
            return out
        return httpx.Response(200, json={"choices": [{"message": {"content": out}}]})


@pytest.fixture
def loaded(engine: Engine, good_cases: Path, embedder: HashingEmbedder) -> Engine:
    run_etl(engine, good_cases, embedder, min_words=40, max_words=350)
    return engine


def make_client(engine: Engine, provider: Provider | None) -> TestClient:
    embedder = HashingEmbedder()
    service = None
    if provider is not None:
        llm = LLMClient(
            base_url="https://llm.example/v1",
            api_key="k",
            model="stub",
            cache=NoCache(),
            transport=httpx.MockTransport(provider),
            sleep=lambda _: None,
            max_retries=1,
        )
        service = AnswerService(
            Retriever(engine, embedder),
            llm,
            top_k=4,
            min_similarity=0.3,
            claim_checker=LexicalClaimChecker(),
        )
    app = create_app(
        AppDeps(
            engine=engine,
            service=service,
            audit=AuditLog(engine),
            sessions=SessionStore(engine),
            embedder_name=embedder.name,
            cors_origins=["http://localhost:3000"],
        )
    )
    return TestClient(app)


BAIL_SENTENCE = "The appellant was released on bail with two sureties."


# --- /chat ---------------------------------------------------------------------------------


def test_chat_answer_shape(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    r = client.post("/chat", json={"question": "Why was bail granted to the appellant?"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "answered"
    assert body["ai_generated"] is True and body["disclaimer"] == DISCLAIMER
    assert len(body["request_id"]) == 32 and len(body["session_id"]) == 32
    (s,) = body["sentences"]
    assert s["support"] in ("supported", "unverified")
    (c,) = body["citations"]
    assert s["citations"] == [c["chunk_id"]]
    assert set(c) == {
        "chunk_id",
        "case_id",
        "case_title",
        "court",
        "decision_date",
        "paragraphs",
        "quote",
        "is_translation",
        "source_url",
    }
    assert "trace" not in body and "notes" not in body  # internal fields stay internal


def test_every_citation_resolves_to_a_paragraph_containing_the_quote(loaded: Engine):
    # PRD R15 acceptance: citations resolve through /cases/{id}/paragraphs/{n}.
    client = make_client(loaded, Provider(first_excerpt_reply()))
    body = client.post("/chat", json={"question": "Why was bail granted?"}).json()
    for c in body["citations"]:
        for n in c["paragraphs"]:
            p = client.get(f"/cases/{c['case_id']}/paragraphs/{n}")
            assert p.status_code == 200
            assert p.json()["text"] in c["quote"]


def test_chat_refusal_has_label_and_no_llm_call(loaded: Engine):
    provider = Provider(first_excerpt_reply("unused"))
    client = make_client(loaded, provider)
    body = client.post("/chat", json={"question": "Will I win my appeal?"}).json()
    assert (body["status"], body["refusal_reason"]) == ("refused", "legal_advice")
    assert body["ai_generated"] is True and body["message"]
    assert provider.prompts == []


def test_chat_abstains_on_unrelated_question(loaded: Engine):
    provider = Provider(first_excerpt_reply("unused"))
    body = (
        make_client(loaded, provider)
        .post("/chat", json={"question": "What is the boiling point of water?"})
        .json()
    )
    assert body["status"] == "abstained" and body["sentences"] == []
    assert provider.prompts == []


def test_rate_limit_maps_to_503_with_label(loaded: Engine):
    client = make_client(loaded, Provider(lambda _: httpx.Response(429)))
    r = client.post("/chat", json={"question": "Why was bail granted?"})
    assert r.status_code == 503
    assert r.json()["error"] == "service_busy" and r.json()["disclaimer"] == DISCLAIMER


def test_provider_error_maps_to_502(loaded: Engine):
    client = make_client(loaded, Provider(lambda _: httpx.Response(400)))
    r = client.post("/chat", json={"question": "Why was bail granted?"})
    assert r.status_code == 502 and r.json()["error"] == "llm_error"


def test_llm_not_configured_is_503(loaded: Engine):
    r = make_client(loaded, None).post("/chat", json={"question": "Why was bail granted?"})
    assert r.status_code == 503 and r.json()["error"] == "llm_not_configured"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "x" * 2001},
        {"question": "ok", "session_id": "../etc"},
        {"question": "ok", "case_id": "bad id"},
        {"question": "ok", "filters": {"language": "Hindi"}},
        {"question": "ok", "unknown": 1},
        {"question": "   "},
    ],
)
def test_invalid_requests_are_422(loaded: Engine, payload: dict[str, object]):
    client = make_client(loaded, Provider(first_excerpt_reply("unused")))
    assert client.post("/chat", json=payload).status_code == 422


def test_single_case_mode(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply("The suit was dismissed.")))
    body = client.post(
        "/chat", json={"question": "What did the court decide?", "case_id": "FX-002"}
    ).json()
    assert {c["case_id"] for c in body["citations"]} <= {"FX-002"}


# --- R28 audit log ---------------------------------------------------------------------


def test_audit_row_has_every_field_and_no_identity(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    body = client.post(
        "/chat",
        json={"question": "Why was bail granted?"},
        headers={"User-Agent": "secret-agent", "X-Forwarded-For": "10.1.2.3"},
    ).json()
    with Session(loaded) as s:
        row = s.get(AuditRecord, body["request_id"])
        assert row is not None
        assert row.question == "Why was bail granted?"
        assert row.retrieved and {"chunk_id", "score", "similarity"} <= set(row.retrieved[0])
        assert row.raw_output and '"status": "answered"' in row.raw_output
        assert row.status == "answered" and row.model == "stub"
        assert row.prompt_version == "answer-v4" and row.latency_ms >= 0
        assert row.final_answer["sentences"] == body["sentences"]
        dump = json.dumps(
            {c.name: str(getattr(row, c.name)) for c in AuditRecord.__table__.columns}
        )
    assert "secret-agent" not in dump and "10.1.2.3" not in dump


def test_refusals_are_audited_too(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply("unused")))
    body = client.post("/chat", json={"question": "Should I file an appeal?"}).json()
    with Session(loaded) as s:
        row = s.get(AuditRecord, body["request_id"])
    assert row is not None and row.status == "refused" and row.refusal_reason == "legal_advice"
    assert any("R24" in n for n in row.guardrail_notes)


# --- R17 sessions ----------------------------------------------------------------------


def test_follow_up_sends_earlier_turn_and_keeps_grounding(loaded: Engine):
    provider = Provider(first_excerpt_reply())
    client = make_client(loaded, provider)
    first = client.post("/chat", json={"question": "Why was bail granted to the appellant?"})
    sid = first.json()["session_id"]
    second = client.post(
        "/chat", json={"question": "What conditions came with it?", "session_id": sid}
    )
    assert second.status_code == 200 and second.json()["session_id"] == sid
    # R17: the follow-up was rewritten into a standalone query once; the first question was not.
    assert len(provider.rewrites) == 1
    assert "What conditions came with it?" in provider.rewrites[0]
    follow_up_prompt = provider.prompts[-1]
    assert "<earlier_turn>" in follow_up_prompt
    assert "Why was bail granted to the appellant?" in follow_up_prompt
    assert follow_up_prompt.index("<earlier_turn>") < follow_up_prompt.index("Excerpts:")
    # Still grounded: every sentence cites a retrieved excerpt.
    assert all(s["citations"] for s in second.json()["sentences"])
    with Session(loaded) as s:
        turns = s.scalars(select(ChatTurn.turn).where(ChatTurn.session_id == sid)).all()
    assert sorted(turns) == [1, 2]


def test_no_session_means_no_history(loaded: Engine):
    provider = Provider(first_excerpt_reply())
    client = make_client(loaded, provider)
    client.post("/chat", json={"question": "Why was bail granted?"})
    client.post("/chat", json={"question": "Why was bail granted again?"})
    assert all("<earlier_turn>" not in p for p in provider.prompts)


# --- R30 streaming ---------------------------------------------------------------------


def _events(raw: str) -> list[tuple[str, dict[str, object]]]:
    out = []
    for block in raw.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_stream_matches_non_stream(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    plain = client.post("/chat", json={"question": "Why was bail granted?"}).json()
    with client.stream("POST", "/chat/stream", json={"question": "Why was bail granted?"}) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        events = _events(r.read().decode())
    assert [e for e, _ in events] == ["status", "answer"]
    streamed = events[1][1]
    assert streamed["sentences"] == plain["sentences"]
    assert streamed["citations"] == plain["citations"]
    assert streamed["ai_generated"] is True


def test_stream_reports_errors_as_event(loaded: Engine):
    client = make_client(loaded, Provider(lambda _: httpx.Response(429)))
    with client.stream("POST", "/chat/stream", json={"question": "Why was bail granted?"}) as r:
        events = _events(r.read().decode())
    assert events[-1][0] == "error" and events[-1][1]["error"] == "service_busy"


# --- cases, paragraphs, stats, health --------------------------------------------------


def test_list_cases_filters_and_pages(loaded: Engine):
    client = make_client(loaded, None)
    all_cases = client.get("/cases").json()
    assert all_cases["total"] == 3 and len(all_cases["items"]) == 3
    assert [c["case_id"] for c in all_cases["items"]] == [
        "FX-001",
        "FX-003",
        "FX-002",
    ]  # newest first
    assert client.get("/cases", params={"case_type": "consumer"}).json()["total"] == 1
    assert client.get("/cases", params={"language": "hi"}).json()["items"][0]["is_translation"]
    assert client.get("/cases", params={"year_to": 2023}).json()["total"] == 1
    assert client.get("/cases", params={"q": "mehta"}).json()["total"] == 1
    page2 = client.get("/cases", params={"page": 2, "page_size": 2}).json()
    assert [c["case_id"] for c in page2["items"]] == ["FX-002"] and page2["total"] == 3


@pytest.mark.parametrize("params", [{"page_size": 101}, {"page": 0}, {"language": "Hindi"}])
def test_list_cases_limits(loaded: Engine, params: dict[str, int | str]):
    assert make_client(loaded, None).get("/cases", params=params).status_code == 422


def test_case_detail(loaded: Engine):
    body = make_client(loaded, None).get("/cases/FX-001").json()
    assert body["title"] == "Arjun Mehta v. State of Fictionland"
    assert body["paragraph_count"] == 7 and body["disclaimer"] == DISCLAIMER
    assert body["summary_ai_generated"] is True  # fixture summary_method is not hand-written
    assert len(body["citations"]) == 5 and all(c["found_in_text"] for c in body["citations"])


def test_not_found(loaded: Engine):
    client = make_client(loaded, None)
    assert client.get("/cases/NOPE").status_code == 404
    assert client.get("/cases/FX-001/paragraphs/999").json()["error"] == "not_found"
    assert client.get("/cases/bad%20id").status_code == 422


def test_paragraph(loaded: Engine):
    body = make_client(loaded, None).get("/cases/FX-003/paragraphs/5").json()
    assert body["paragraph_id"] == "FX-003#p5" and body["is_translation"] is True
    assert "refund" in body["text"]


def test_paragraph_range_matches_single_paragraphs(loaded: Engine):
    client = make_client(loaded, None)
    body = client.get("/cases/FX-001/paragraphs").json()
    ns = [p["n"] for p in body["items"]]
    assert ns == sorted(ns) and len(ns) == body["paragraph_count"] and body["next_from"] is None
    for p in body["items"]:
        assert p == client.get(f"/cases/FX-001/paragraphs/{p['n']}").json()


def test_paragraph_range_window_and_next(loaded: Engine):
    client = make_client(loaded, None)
    body = client.get("/cases/FX-001/paragraphs", params={"from": 2, "to": 3}).json()
    assert [p["n"] for p in body["items"]] == [2, 3] and body["next_from"] == 4
    tr = client.get("/cases/FX-003/paragraphs", params={"from": 5, "to": 5}).json()
    assert tr["is_translation"] is True and tr["items"][0]["is_translation"] is True


@pytest.mark.parametrize(
    ("params", "code"),
    [({"from": 5, "to": 4}, "invalid_range"), ({"from": 0, "to": 200}, "range_too_large")],
)
def test_paragraph_range_limits(loaded: Engine, params: dict[str, int], code: str):
    r = make_client(loaded, None).get("/cases/FX-001/paragraphs", params=params)
    assert r.status_code == 422 and r.json()["error"] == code


def test_paragraph_range_unknown_case(loaded: Engine):
    client = make_client(loaded, None)
    assert client.get("/cases/NOPE/paragraphs").json()["error"] == "not_found"
    assert client.get("/cases/FX-001/paragraphs", params={"from": -1}).status_code == 422


def test_stats_match_metadata(loaded: Engine, good_cases: Path):
    # PRD R10 acceptance: counts match a direct count over metadata.json files.
    body = make_client(loaded, None).get("/stats").json()
    metas = [json.loads((d / "metadata.json").read_text()) for d in good_cases.iterdir()]
    assert body["total_cases"] == len(metas)
    for field, key in [
        ("case_type", "by_case_type"),
        ("outcome", "by_outcome"),
        ("language_original", "by_language"),
    ]:
        expected: dict[str, int] = {}
        for m in metas:
            expected[m[field]] = expected.get(m[field], 0) + 1
        assert {c["key"]: c["count"] for c in body[key]} == expected
    assert {c["key"] for c in body["by_year"]} == {"2023", "2024"}
    assert "this sample" in body["note"]


def test_health(loaded: Engine):
    configured = make_client(loaded, Provider(first_excerpt_reply("x"))).get("/health").json()
    assert (
        configured
        == {
            "status": "ok",
            "database": True,
            "cases": 3,
            "chunks": configured["chunks"],
            "embedder": "hashing-v2",
            "llm_configured": True,
        }
        and configured["chunks"] > 0
    )
    assert make_client(loaded, None).get("/health").json()["status"] == "degraded"


def test_cors_allows_the_ui_origin_only(loaded: Engine):
    client = make_client(loaded, None)
    ok = client.options(
        "/cases",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = client.options(
        "/cases",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers


def test_openapi_lists_every_route(loaded: Engine):
    paths = set(make_client(loaded, None).get("/openapi.json").json()["paths"])
    assert paths == {
        "/chat",
        "/chat/stream",
        "/cases",
        "/cases/{case_id}",
        "/cases/{case_id}/paragraphs",
        "/cases/{case_id}/paragraphs/{n}",
        "/feedback",
        "/stats",
        "/health",
        "/sessions",
        "/sessions/{session_id}",
    }


# --- chat sessions: new, list, read, continue ----------------------------------------------


def test_new_chat_then_continue_with_context(loaded: Engine):
    provider = Provider(first_excerpt_reply())
    client = make_client(loaded, provider)
    new = client.post("/sessions")
    assert new.status_code == 201
    sid = new.json()["session_id"]
    assert new.json()["title"] == "New chat" and new.json()["turn_count"] == 0

    a1 = client.post("/chat", json={"question": "Why was bail granted?", "session_id": sid})
    a2 = client.post("/chat", json={"question": "And what were the conditions?", "session_id": sid})
    assert a1.json()["session_id"] == sid == a2.json()["session_id"]
    assert "Why was bail granted?" in provider.prompts[-1]  # turn 1 is context for turn 2

    info = client.get(f"/sessions/{sid}").json()
    assert info["title"] == "Why was bail granted?"  # titled by its first question
    assert [t["question"] for t in info["turns"]] == [
        "Why was bail granted?",
        "And what were the conditions?",
    ]


def test_read_back_matches_what_was_shown(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    shown = client.post("/chat", json={"question": "Why was bail granted?"}).json()
    (turn,) = client.get(f"/sessions/{shown['session_id']}").json()["turns"]
    assert turn["answer"] == shown and turn["status"] == shown["status"]


def test_chat_without_session_id_starts_and_lists_a_new_chat(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    sid = client.post("/chat", json={"question": "Why was bail granted?"}).json()["session_id"]
    listed = client.get("/sessions").json()
    assert listed["total"] == 1 and listed["items"][0]["session_id"] == sid
    assert listed["items"][0]["turn_count"] == 1


def test_chats_do_not_share_context(loaded: Engine):
    provider = Provider(first_excerpt_reply())
    client = make_client(loaded, provider)
    a = client.post("/sessions").json()["session_id"]
    b = client.post("/sessions").json()["session_id"]
    client.post("/chat", json={"question": "Why was bail granted?", "session_id": a})
    client.post("/chat", json={"question": "What did the commission order?", "session_id": b})
    assert "<earlier_turn>" not in provider.prompts[-1]  # b's first turn sees nothing of a
    client.post("/chat", json={"question": "Any conditions?", "session_id": a})
    assert "Why was bail granted?" in provider.prompts[-1]
    assert "What did the commission order?" not in provider.prompts[-1]


def test_refused_and_abstained_turns_are_kept(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    sid = client.post("/sessions").json()["session_id"]
    client.post("/chat", json={"question": "Will I win my appeal?", "session_id": sid})
    client.post(
        "/chat", json={"question": "What is the boiling point of water?", "session_id": sid}
    )
    turns = client.get(f"/sessions/{sid}").json()["turns"]
    assert [t["status"] for t in turns] == ["refused", "abstained"]
    assert turns[0]["answer"]["refusal_reason"] == "legal_advice"
    assert all(t["answer"]["ai_generated"] for t in turns)


def test_recent_chats_first_and_paged(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    old = client.post("/sessions").json()["session_id"]
    new = client.post("/sessions").json()["session_id"]
    client.post("/chat", json={"question": "Why was bail granted?", "session_id": old})
    items = client.get("/sessions").json()["items"]
    assert [i["session_id"] for i in items] == [old, new]  # using a chat moves it to the top
    page = client.get("/sessions", params={"page": 2, "page_size": 1}).json()
    assert page["total"] == 2 and [i["session_id"] for i in page["items"]] == [new]


def test_chats_survive_a_restart(loaded: Engine):
    first = make_client(loaded, Provider(first_excerpt_reply()))
    sid = first.post("/chat", json={"question": "Why was bail granted?"}).json()["session_id"]
    provider = Provider(first_excerpt_reply())
    fresh = make_client(loaded, provider)  # a new app instance on the same database
    assert fresh.get(f"/sessions/{sid}").json()["turn_count"] == 1
    fresh.post("/chat", json={"question": "Any conditions?", "session_id": sid})
    assert "Why was bail granted?" in provider.prompts[-1]


def test_unknown_session_is_404_not_a_silent_new_chat(loaded: Engine):
    provider = Provider(first_excerpt_reply())
    client = make_client(loaded, provider)
    r = client.post("/chat", json={"question": "Why was bail granted?", "session_id": "nope"})
    assert r.status_code == 404 and r.json()["error"] == "session_not_found"
    assert provider.prompts == []
    assert client.get("/sessions/nope").status_code == 404
    assert client.get("/sessions/bad%20id").status_code == 422


def test_long_question_titles_are_shortened(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    q = "Why was bail granted " + "in this matter " * 20
    sid = client.post("/chat", json={"question": q}).json()["session_id"]
    title = client.get(f"/sessions/{sid}").json()["title"]
    assert len(title) <= 80 and title.endswith("…")


# --- feedback and problem reports (G15, contestability) ------------------------------------


def _answered(client: TestClient) -> str:
    body = client.post("/chat", json={"question": "Why was bail granted to the appellant?"}).json()
    assert body["status"] == "answered"
    return body["request_id"]


def test_thumb_and_report_are_stored_with_the_request(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    rid = _answered(client)
    t = client.post(
        "/feedback", json={"request_id": rid, "kind": "thumb", "sentence": 0, "value": "down"}
    )
    assert t.status_code == 201
    assert t.json()["request_id"] == rid and "does not change answers" in t.json()["message"]
    r = client.post(
        "/feedback",
        json={"request_id": rid, "kind": "report", "category": "wrong_outcome", "comment": " x "},
    )
    assert r.status_code == 201
    with Session(loaded) as s:
        rows = s.scalars(select(Feedback).order_by(Feedback.id)).all()
    assert [(f.kind, f.sentence, f.value, f.category, f.comment) for f in rows] == [
        ("thumb", 0, "down", None, None),
        ("report", None, None, "wrong_outcome", "x"),
    ]


def test_feedback_for_unknown_answer_is_404(loaded: Engine):
    r = make_client(loaded, None).post(
        "/feedback", json={"request_id": "nope", "kind": "report", "category": "other"}
    )
    assert r.status_code == 404 and r.json()["error"] == "unknown_request"


def test_feedback_sentence_must_exist(loaded: Engine):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    rid = _answered(client)
    r = client.post(
        "/feedback", json={"request_id": rid, "kind": "thumb", "sentence": 5, "value": "up"}
    )
    assert r.status_code == 422 and r.json()["error"] == "invalid_sentence"


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "thumb", "value": "up"},  # thumb without a sentence
        {"kind": "report"},  # report without a category
        {"kind": "report", "category": "other", "value": "up"},
        {"kind": "thumb", "sentence": 0, "category": "other"},
        {"kind": "report", "category": "other", "comment": "x" * 1001},
        {"kind": "report", "category": "other", "email": "a@b.c"},  # no identity fields
        {"kind": "rating", "category": "other"},
    ],
)
def test_invalid_feedback_is_422(loaded: Engine, payload: dict[str, object]):
    client = make_client(loaded, Provider(first_excerpt_reply()))
    rid = _answered(client)
    assert client.post("/feedback", json={"request_id": rid, **payload}).status_code == 422


def test_feedback_has_no_identity_columns(loaded: Engine):
    cols = set(Feedback.__table__.columns.keys())
    assert cols == {
        "id",
        "created_at",
        "request_id",
        "kind",
        "sentence",
        "value",
        "category",
        "comment",
    }
