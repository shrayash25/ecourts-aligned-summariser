"""Turn raw model output into an Answer (R13, R15).

The model must return JSON. Citations must be IDs of retrieved chunks. A citation to a single
paragraph inside a retrieved chunk ("C#p5" when "C#p4-5" was retrieved) is mapped to that
chunk. Any other citation is dropped. Until the claim check (R21) runs, every sentence is
"unverified".
"""

import json
import re

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ecourts_rag.answer.models import (
    ABSTAIN_MESSAGE,
    Answer,
    AnswerSentence,
    CitationOut,
)
from ecourts_rag.guardrails.messages import LEGAL_AID_MESSAGE, OUT_OF_SCOPE_MESSAGE
from ecourts_rag.retrieval.search import RetrievedChunk

_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)
_ID = re.compile(r"^(?P<case>.+)#p(?P<lo>\d+)(?:-(?P<hi>\d+))?$")


class _Sentence(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str = Field(min_length=1)
    citations: list[str] = Field(default_factory=list)


class _ModelAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")
    status: str
    sentences: list[_Sentence] = Field(default_factory=list)
    not_covered: str | None = None


def parse_model_output(raw: str) -> _ModelAnswer | None:
    text = raw.strip()
    m = _FENCE.match(text)
    if m:
        text = m.group(1)
    try:
        return _ModelAnswer.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError):
        return None


def resolve_citation(raw_id: str, chunks: dict[str, RetrievedChunk]) -> str | None:
    cid = raw_id.strip().strip("[]()").strip()
    if cid in chunks:
        return cid
    m = _ID.match(cid)
    if not m:
        return None
    lo = int(m["lo"])
    hi = int(m["hi"] or lo)
    for chunk in chunks.values():
        if chunk.case_id == m["case"] and chunk.para_from <= lo and hi <= chunk.para_to:
            return chunk.chunk_id
    return None


def citation_out(c: RetrievedChunk) -> CitationOut:
    return CitationOut(
        chunk_id=c.chunk_id,
        case_id=c.case_id,
        case_title=c.case_title,
        court=c.court,
        decision_date=c.decision_date,
        paragraphs=list(range(c.para_from, c.para_to + 1)),
        quote=c.text,
        is_translation=c.is_translation,
        source_url=c.source_url,
    )


def abstained(
    request_id: str, note: str, *, model: str | None = None, prompt_version: str | None = None
) -> Answer:
    return Answer(
        status="abstained",
        sentences=[],
        citations=[],
        request_id=request_id,
        message=ABSTAIN_MESSAGE,
        notes=[note],
        model=model,
        prompt_version=prompt_version,
    )


def refused(
    request_id: str,
    reason: str,
    note: str,
    *,
    model: str | None = None,
    prompt_version: str | None = None,
) -> Answer:
    """R24/R25: a refusal still carries the AI label and disclaimer (R27)."""
    return Answer(
        status="refused",
        sentences=[],
        citations=[],
        request_id=request_id,
        refusal_reason=reason,
        message=LEGAL_AID_MESSAGE if reason == "legal_advice" else OUT_OF_SCOPE_MESSAGE,
        notes=[note],
        model=model,
        prompt_version=prompt_version,
    )


def assemble(
    raw: str,
    retrieved: list[RetrievedChunk],
    *,
    request_id: str,
    model: str,
    prompt_version: str,
) -> Answer:
    meta = {"model": model, "prompt_version": prompt_version}
    parsed = parse_model_output(raw)
    if parsed is None:
        return abstained(request_id, "model output was not valid JSON", **meta)
    if parsed.status in ("legal_advice", "out_of_scope"):
        return refused(request_id, parsed.status, f"model status: {parsed.status}", **meta)
    if parsed.status != "answered" or not parsed.sentences:
        return abstained(request_id, f"model status: {parsed.status}", **meta)

    by_id = {c.chunk_id: c for c in retrieved}
    notes: list[str] = []
    sentences: list[AnswerSentence] = []
    used: list[str] = []
    for s in parsed.sentences:
        valid: list[str] = []
        for raw_id in s.citations:
            cid = resolve_citation(raw_id, by_id)
            if cid is None:
                notes.append(f"dropped unknown citation {raw_id!r}")
            elif cid not in valid:
                valid.append(cid)
        sentences.append(AnswerSentence(s.text.strip(), valid, "unverified"))
        used.extend(c for c in valid if c not in used)

    return Answer(
        status="answered",
        sentences=sentences,
        citations=[citation_out(by_id[c]) for c in used],
        request_id=request_id,
        not_covered=_safe_note(parsed.not_covered, notes),
        notes=notes,
        model=model,
        prompt_version=prompt_version,
    )


_NOTE_UNSAFE = re.compile(r"\d|\bv\.?\s|\bvs\b|section|article|act\b|\bipc\b|crpc", re.I)


def _safe_note(note: str | None, notes: list[str]) -> str | None:
    """The "not covered" note has no citation, so it may carry no facts: anything with a
    number, a case name pattern or a legal reference is dropped (R20 spirit)."""
    if not note or not note.strip():
        return None
    text = " ".join(note.split())[:240]
    if _NOTE_UNSAFE.search(text):
        notes.append(f"dropped not_covered note: {text[:80]!r}")
        return None
    return text
