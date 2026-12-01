"""Question in, guarded answer out.

1. Question checks (R24, R26): refuse clear advice requests and injection attempts, no LLM call.
2. Retrieval; abstain on weak evidence (R18), no LLM call.
3. One LLM call with the grounded prompt (R13); the model may also refuse (R24, R25).
4. Assembly (R15), then the post-answer guardrails (R19-R23, R26).
Every outcome, including refusals and abstentions, carries the AI label (R27).
"""

import uuid
from typing import Protocol

from ecourts_rag.answer.assemble import abstained, assemble, refused
from ecourts_rag.answer.models import Answer, Turn
from ecourts_rag.answer.prompts import PROMPT_VERSION, SYSTEM, build_messages
from ecourts_rag.guardrails.claims import ClaimChecker
from ecourts_rag.guardrails.evidence import evidence_is_weak
from ecourts_rag.guardrails.pipeline import apply_guardrails
from ecourts_rag.guardrails.question import check_question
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

    def case_overview(self, case_id: str, *, top_k: int = 8) -> list[RetrievedChunk]: ...


class AnswerService:
    def __init__(
        self,
        retriever: Searcher,
        llm: ChatModel,
        *,
        top_k: int = 8,
        min_similarity: float = 0.0,
        claim_checker: ClaimChecker | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.top_k = top_k
        self.min_similarity = min_similarity
        self.claim_checker = claim_checker

    def answer(
        self,
        question: str,
        *,
        filters: Filters | None = None,
        history: list[Turn] | None = None,
    ) -> Answer:
        question = question.strip()
        if not 1 <= len(question) <= MAX_QUESTION_CHARS:
            raise ValueError(f"question must be 1-{MAX_QUESTION_CHARS} characters")
        request_id = uuid.uuid4().hex

        verdict = check_question(question)
        if verdict.refused and verdict.reason:
            return refused(request_id, verdict.reason, f"{verdict.rule}: question rule")

        # R17: a follow-up like "what about the second appeal?" retrieves better with the
        # previous question attached. Only an answered turn may steer retrieval: a refused or
        # abstained question would otherwise lift an unrelated follow-up past R18.
        search_text = question
        if history and history[-1].status == "answered":
            search_text = f"{history[-1].question}\n{question}"
        chunks = self.retriever.search(search_text, filters=filters, top_k=self.top_k)
        trace: dict[str, object] = {
            "retrieved": [
                {
                    "chunk_id": c.chunk_id,
                    "score": c.score,
                    "keyword_rank": c.keyword_rank,
                    "vector_rank": c.vector_rank,
                    "similarity": c.similarity,
                }
                for c in chunks
            ]
        }
        if evidence_is_weak(chunks, self.min_similarity):
            # Single-case mode: the user chose the judgment, so a question with nothing to
            # search on ("summarise this") is answered from its opening and closing parts.
            case_id = filters.case_id if filters else None
            overview = self.retriever.case_overview(case_id, top_k=self.top_k) if case_id else []
            if not overview:
                weak = abstained(
                    request_id, "R18: weak or no evidence", prompt_version=PROMPT_VERSION
                )
                weak.trace = trace
                return weak
            chunks = overview
            trace["overview"] = [c.chunk_id for c in chunks]

        response = self.llm.chat(
            build_messages(question, chunks, history),
            prompt_version=PROMPT_VERSION,
            json_output=True,
        )
        trace["raw_output"] = response.text
        trace["cached"] = response.cached
        draft = assemble(
            response.text,
            chunks,
            request_id=request_id,
            model=response.model,
            prompt_version=PROMPT_VERSION,
        )
        final = apply_guardrails(
            draft, chunks, system_prompt=SYSTEM, claim_checker=self.claim_checker
        )
        final.trace = trace
        return final
