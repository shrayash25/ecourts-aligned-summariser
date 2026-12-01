"""Question in, guarded answer out.

1. Question checks (R24, R26): refuse clear advice requests and injection attempts, no LLM call.
   Small talk ("hi", "what can you do?") gets a fixed reply, no search and no LLM call.
2. Follow-ups: one LLM call rewrites the question into a standalone search query (R17).
3. Retrieval; abstain only when nothing at all is found (R18), no LLM call. In single-case
   mode, a question with nothing to search on uses the judgment's opening and closing parts.
4. One LLM call with the grounded prompt (R13); the model may also refuse (R24, R25), or say
   the excerpts are insufficient.
5. Assembly (R15), then the post-answer guardrails (R19-R23, R26).
Every outcome, including refusals and abstentions, carries the AI label (R27).
"""

import uuid
from typing import Protocol

from ecourts_rag.answer.assemble import abstained, assemble, refused
from ecourts_rag.answer.models import Answer, Turn
from ecourts_rag.answer.prompts import (
    PROMPT_VERSION,
    REWRITE_VERSION,
    SYSTEM,
    build_messages,
    build_rewrite_messages,
)
from ecourts_rag.answer.smalltalk import smalltalk_reply
from ecourts_rag.guardrails.claims import ClaimChecker
from ecourts_rag.guardrails.evidence import evidence_is_weak
from ecourts_rag.guardrails.pipeline import apply_guardrails
from ecourts_rag.guardrails.question import check_question
from ecourts_rag.llm.client import LLMError, LLMResponse, Message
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
        reply = smalltalk_reply(question)
        if reply is not None:
            return Answer(
                status="chat",
                sentences=[],
                citations=[],
                request_id=request_id,
                message=reply,
                notes=["small talk: fixed reply"],
                prompt_version="smalltalk",
            )

        # R17: a follow-up like "what about the second appeal?" retrieves better with the
        # previous question attached. Only an answered turn may steer retrieval: a refused or
        # abstained question would otherwise lift an unrelated follow-up past R18.
        search_text = self._standalone(question, history or [])
        chunks = self.retriever.search(search_text, filters=filters, top_k=self.top_k)
        trace: dict[str, object] = {
            "search_query": search_text,
            "retrieved": [
                {
                    "chunk_id": c.chunk_id,
                    "score": c.score,
                    "keyword_rank": c.keyword_rank,
                    "vector_rank": c.vector_rank,
                    "similarity": c.similarity,
                }
                for c in chunks
            ],
        }
        # Single-case mode: the user chose the judgment. A question that matches no keyword
        # in it ("summarise this", "tell me about this") is answered from the judgment's
        # opening and closing parts, which hold the facts and the decision. Vector hits alone
        # on such a question are close to random paragraphs.
        case_id = filters.case_id if filters else None
        if case_id and not any(c.keyword_rank is not None for c in chunks):
            overview = self.retriever.case_overview(case_id, top_k=self.top_k)
            if overview:
                chunks = overview
                trace["overview"] = [c.chunk_id for c in chunks]
        if evidence_is_weak(chunks, self.min_similarity) and "overview" not in trace:
            weak = abstained(request_id, "R18: weak or no evidence", prompt_version=PROMPT_VERSION)
            weak.trace = trace
            return weak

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

    def _standalone(self, question: str, history: list[Turn]) -> str:
        """R17: a follow-up like "what about the costs?" is rewritten by the model into a
        standalone search query. Only answered turns are context: a refused or abstained
        question must not steer retrieval. If the rewrite fails, fall back to the previous
        question plus the new one."""
        context = [t for t in history if t.status == "answered"]
        if not context:
            return question
        try:
            response = self.llm.chat(
                build_rewrite_messages(question, context[-3:]),
                prompt_version=REWRITE_VERSION,
            )
        except LLMError:
            return f"{context[-1].question}\n{question}"
        rewritten = " ".join(response.text.split()).strip().strip('"')
        if not rewritten or len(rewritten) > 400:
            return f"{context[-1].question}\n{question}"
        return rewritten
