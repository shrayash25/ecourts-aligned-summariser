"""LLM client for any OpenAI-compatible chat endpoint (R39).

- Retries rate-limit (429) and server (5xx) errors with exponential backoff, honouring
  Retry-After. When retries run out it raises ServiceBusy, which the API maps to
  `service_busy`.
- Caches responses by (model, prompt version, messages, parameters), so re-running an
  evaluation on unchanged inputs makes no provider calls.
- Sends no user identity: the request has only the model, messages and parameters.
- Records every call in a usage log (tokens, cache hits, failures), so spend is tracked.
"""

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx


class LLMError(Exception):
    """The provider returned something unusable (bad request, bad auth, bad payload)."""


class ServiceBusy(LLMError):
    """Rate limit or server errors persisted after all retries."""


@dataclass(frozen=True)
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    cached: bool


class ResponseCache(Protocol):
    def get(self, key: str) -> str | None: ...

    def put(self, key: str, model: str, text: str) -> None: ...


@dataclass(frozen=True)
class Usage:
    model: str
    purpose: str  # the prompt version, e.g. "answer-v4" or "rewrite-v1"
    outcome: str  # "ok" | "cached" | "http_<status>" | "network_error"
    prompt_tokens: int = 0
    completion_tokens: int = 0


class UsageRecorder(Protocol):
    def record(self, usage: Usage) -> None: ...


class NoUsage:
    def record(self, usage: Usage) -> None:
        return None


class MemoryCache:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def put(self, key: str, model: str, text: str) -> None:
        self.store[key] = text


class NoCache:
    def get(self, key: str) -> str | None:
        return None

    def put(self, key: str, model: str, text: str) -> None:
        return None


def cache_key(
    model: str, prompt_version: str, messages: list[Message], params: dict[str, Any]
) -> str:
    payload = json.dumps(
        {
            "model": model,
            "prompt_version": prompt_version,
            "messages": [[m.role, m.content] for m in messages],
            "params": params,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


RETRYABLE = {429, 500, 502, 503, 504}


class LLMClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        cache: ResponseCache | None = None,
        usage: UsageRecorder | None = None,
        timeout: float = 60.0,
        max_retries: int = 4,
        backoff_base: float = 2.0,
        max_backoff: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not model:
            raise LLMError("LLM_MODEL is not set")
        if not api_key:
            raise LLMError("LLM_API_KEY is not set")
        self.model = model
        self._api_key = api_key
        self.cache = cache or NoCache()
        self.usage = usage or NoUsage()
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.max_backoff = max_backoff
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )

    def _delay(self, attempt: int, response: httpx.Response | None) -> float:
        if response is not None:
            retry_after = response.headers.get("retry-after")
            if retry_after:
                try:
                    return min(float(retry_after), self.max_backoff)
                except ValueError:
                    pass
        return min(self.backoff_base * (2**attempt), self.max_backoff)

    def chat(
        self,
        messages: list[Message],
        *,
        prompt_version: str,
        temperature: float = 0.0,
        json_output: bool = False,
    ) -> LLMResponse:
        params: dict[str, Any] = {"temperature": temperature}
        if json_output:
            params["response_format"] = {"type": "json_object"}
        key = cache_key(self.model, prompt_version, messages, params)
        hit = self.cache.get(key)
        if hit is not None:
            self.usage.record(Usage(self.model, prompt_version, "cached"))
            return LLMResponse(hit, self.model, cached=True)

        body = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            **params,
        }
        last_error = ""
        for attempt in range(self.max_retries + 1):
            response: httpx.Response | None = None
            try:
                response = self._http.post("chat/completions", json=body)
            except httpx.TransportError as e:
                last_error = f"network error: {type(e).__name__}"
                self.usage.record(Usage(self.model, prompt_version, "network_error"))
            else:
                if response.status_code == 200:
                    prompt_tokens, completion_tokens = _token_counts(response)
                    self.usage.record(
                        Usage(self.model, prompt_version, "ok", prompt_tokens, completion_tokens)
                    )
                    text = _extract_text(response)
                    self.cache.put(key, self.model, text)
                    return LLMResponse(text, self.model, cached=False)
                self.usage.record(Usage(self.model, prompt_version, f"http_{response.status_code}"))
                if response.status_code not in RETRYABLE:
                    detail = self._safe_detail(response)
                    raise LLMError(f"provider returned HTTP {response.status_code}: {detail}")
                last_error = f"HTTP {response.status_code}"
            if attempt < self.max_retries:
                self._sleep(self._delay(attempt, response))
        raise ServiceBusy(f"gave up after {self.max_retries + 1} attempts ({last_error})")

    def _safe_detail(self, response: httpx.Response, limit: int = 300) -> str:
        """Short provider error text for diagnosis, with the API key removed."""
        text = response.text.replace(self._api_key, "***") if self._api_key else response.text
        return " ".join(text.split())[:limit]

    def close(self) -> None:
        self._http.close()


def _extract_text(response: httpx.Response) -> str:
    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise LLMError("provider response has no message content") from e
    if not isinstance(content, str):
        raise LLMError("provider message content is not text")
    return content


def _token_counts(response: httpx.Response) -> tuple[int, int]:
    """(prompt, completion) tokens from the OpenAI-style `usage` block; (0, 0) if absent."""
    try:
        u = response.json().get("usage") or {}
        return int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
    except (ValueError, AttributeError, TypeError):
        return 0, 0
