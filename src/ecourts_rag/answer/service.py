"""Retrieve, prompt, assemble (R13). Guardrails (M6) plug in after assembly."""

import uuid
from typing import Protocol

from ecourts_rag.answer.assemble import abstained, assemble
from ecourts_rag.answer.models import Answer
from ecourts_rag.answer.prompts import PROMPT_VERSION, build_messages
from ecourts_rag.llm.client import LLMResponse, Message
from ecourts_rag.retrieval.search import Filters, RetrievedChunk

MAX_QUESTION_CHARS = 2000


class ChatModel(Protocol):
    model: str

    def chat(
        self,
        messages: list[Message],
        *,
        prompt_version: str,
        temperature: float = 0.0,
        json_output: bool = False,
    ) -> LLMResponse: ...


class Searcher(Protocol):
    def search(
        self, question: str, *, filters: Filters | None = None, top_k: int = 8
    ) -> list[RetrievedChunk]: ...


class AnswerService:
    def __init__(self, retriever: Searcher, llm: ChatModel, *, top_k: int = 8) -> None:
        self.retriever = retriever
        self.llm = llm
        self.top_k = top_k

    def answer(self, question: str, *, filters: Filters | None = None) -> Answer:
        question = question.strip()
        if not 1 <= len(question) <= MAX_QUESTION_CHARS:
            raise ValueError(f"question must be 1-{MAX_QUESTION_CHARS} characters")
        request_id = uuid.uuid4().hex

        chunks = self.retriever.search(question, filters=filters, top_k=self.top_k)
        if not chunks:
            return abstained(request_id, "no chunks retrieved", prompt_version=PROMPT_VERSION)

        response = self.llm.chat(
            build_messages(question, chunks), prompt_version=PROMPT_VERSION, json_output=True
        )
        return assemble(
            response.text,
            chunks,
            request_id=request_id,
            model=response.model,
            prompt_version=PROMPT_VERSION,
        )
