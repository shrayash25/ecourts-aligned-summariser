import json

import httpx
import pytest

from ecourts_rag.llm.client import (
    LLMClient,
    LLMError,
    MemoryCache,
    Message,
    ServiceBusy,
    cache_key,
)

MSGS = [Message("system", "s"), Message("user", "u")]


def ok(text: str = "hello") -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


class Server:
    """Fake OpenAI-compatible endpoint: plays back a list of responses, records requests."""

    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def client(server: Server, sleeps: list[float], **kw: object) -> LLMClient:
    return LLMClient(
        base_url="https://llm.example/v1",
        api_key="test-key",
        model="test-model",
        transport=httpx.MockTransport(server),
        sleep=sleeps.append,
        **kw,  # type: ignore[arg-type]
    )


def test_success_sends_expected_request():
    server, sleeps = Server(ok("hi")), []
    r = client(server, sleeps).chat(MSGS, prompt_version="v1", json_output=True)
    assert (r.text, r.model, r.cached) == ("hi", "test-model", False)
    (req,) = server.requests
    assert str(req.url) == "https://llm.example/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer test-key"
    body = json.loads(req.content)
    assert body == {
        "model": "test-model",
        "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
    }


def test_no_user_identity_in_request():
    server = Server(ok())
    client(server, []).chat(MSGS, prompt_version="v1")
    body = json.loads(server.requests[0].content)
    assert set(body) == {"model", "messages", "temperature"}


def test_retries_rate_limit_then_succeeds():
    server, sleeps = Server(httpx.Response(429), httpx.Response(503), ok("done")), []
    r = client(server, sleeps).chat(MSGS, prompt_version="v1")
    assert r.text == "done" and len(server.requests) == 3
    assert sleeps == [2.0, 4.0]  # exponential backoff


def test_retry_after_header_is_honoured_and_capped():
    server, sleeps = Server(httpx.Response(429, headers={"Retry-After": "7"}), ok()), []
    client(server, sleeps).chat(MSGS, prompt_version="v1")
    assert sleeps == [7.0]
    server, sleeps = Server(httpx.Response(429, headers={"Retry-After": "999"}), ok()), []
    client(server, sleeps).chat(MSGS, prompt_version="v1")
    assert sleeps == [60.0]


def test_gives_up_with_service_busy():
    server, sleeps = Server(*[httpx.Response(429)] * 3), []
    with pytest.raises(ServiceBusy):
        client(server, sleeps, max_retries=2).chat(MSGS, prompt_version="v1")
    assert len(server.requests) == 3 and len(sleeps) == 2


def test_network_errors_are_retried():
    server = Server(httpx.ConnectError("boom"), ok("ok"))
    assert client(server, []).chat(MSGS, prompt_version="v1").text == "ok"


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_client_errors_are_not_retried(status: int):
    server = Server(httpx.Response(status))
    with pytest.raises(LLMError) as e:
        client(server, []).chat(MSGS, prompt_version="v1")
    assert not isinstance(e.value, ServiceBusy)
    assert len(server.requests) == 1


def test_error_message_has_provider_detail_but_not_the_key():
    server = Server(httpx.Response(404, text='{"error": {"message": "model test-key not found"}}'))
    with pytest.raises(LLMError) as e:
        client(server, []).chat(MSGS, prompt_version="v1")
    msg = str(e.value)
    assert "HTTP 404" in msg and "not found" in msg
    assert "test-key" not in msg and "***" in msg


@pytest.mark.parametrize(
    "payload", [{}, {"choices": []}, {"choices": [{"message": {"content": None}}]}]
)
def test_bad_payload_is_an_error(payload: object):
    server = Server(httpx.Response(200, json=payload))
    with pytest.raises(LLMError):
        client(server, []).chat(MSGS, prompt_version="v1")


def test_cache_hit_makes_no_call():
    cache = MemoryCache()
    first = client(Server(ok("cached text")), [], cache=cache).chat(MSGS, prompt_version="v1")
    server = Server()  # any call would fail: no responses queued
    second = client(server, [], cache=cache).chat(MSGS, prompt_version="v1")
    assert not first.cached and second.cached and second.text == "cached text"
    assert server.requests == []


def test_failed_call_is_not_cached():
    cache = MemoryCache()
    with pytest.raises(LLMError):
        client(Server(httpx.Response(400)), [], cache=cache).chat(MSGS, prompt_version="v1")
    assert cache.store == {}


def test_cache_key_changes_with_inputs():
    base = cache_key("m", "v1", MSGS, {"temperature": 0.0})
    assert base != cache_key("m2", "v1", MSGS, {"temperature": 0.0})
    assert base != cache_key("m", "v2", MSGS, {"temperature": 0.0})
    assert base != cache_key("m", "v1", MSGS[:1], {"temperature": 0.0})
    assert base != cache_key("m", "v1", MSGS, {"temperature": 0.5})


def test_missing_model_or_key_refuses_to_start():
    with pytest.raises(LLMError, match="LLM_MODEL"):
        LLMClient(base_url="https://x", api_key="k", model="")
    with pytest.raises(LLMError, match="LLM_API_KEY"):
        LLMClient(base_url="https://x", api_key="", model="m")


class Usages:
    def __init__(self) -> None:
        self.rows: list = []

    def record(self, usage) -> None:
        self.rows.append(usage)


def test_usage_recorded_for_calls_cache_hits_and_retries():
    from ecourts_rag.llm.client import Usage

    usages = Usages()
    with_tokens = httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": "hi"}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30},
        },
    )
    server = Server(httpx.Response(429), with_tokens)
    c = client(server, [], cache=MemoryCache(), usage=usages)
    c.chat(MSGS, prompt_version="answer-v4")
    c.chat(MSGS, prompt_version="answer-v4")  # same request: cache hit, no provider call
    assert usages.rows == [
        Usage("test-model", "answer-v4", "http_429"),
        Usage("test-model", "answer-v4", "ok", 120, 30),
        Usage("test-model", "answer-v4", "cached"),
    ]


def test_estimated_cost_counts_only_billed_calls():
    from ecourts_rag.llm.pg_usage import UsageLine, estimated_cost

    lines = [
        UsageLine("m", "answer-v4", "ok", 2, 1_000_000, 100_000),
        UsageLine("m", "answer-v4", "cached", 5, 0, 0),
        UsageLine("m", "answer-v4", "http_429", 1, 0, 0),
    ]
    assert estimated_cost(lines, 0.25, 1.50) == pytest.approx(0.25 + 0.15)
