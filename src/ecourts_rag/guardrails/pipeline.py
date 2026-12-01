"""Run the post-answer guardrails in order and rebuild the answer (R19-R23, R26, R27).

Order: citation (R19), prompt leak (R26), legal references (R20), case attribution (R22),
outcome (R23), then claim support (R21) on what is left. A sentence that fails a hard check
(no valid citation, prompt leak, legal reference or number not in the source, wrong case,
wrong outcome) is removed, and the reason is kept in `answer.notes` for the audit log. A
sentence the claim check cannot confirm is kept and marked "unverified" (shown as "Not
confirmed"). If no sentence is left, the answer abstains.
"""

from dataclasses import replace

from ecourts_rag.answer.assemble import citation_out
from ecourts_rag.answer.models import ABSTAIN_MESSAGE, Answer, AnswerSentence
from ecourts_rag.guardrails.claims import ClaimChecker, ClaimInput
from ecourts_rag.guardrails.sentences import (
    check_case_attribution,
    check_has_citation,
    check_legal_references,
    check_outcome,
    check_prompt_leak,
)
from ecourts_rag.retrieval.search import RetrievedChunk


def _evidence(cited: list[RetrievedChunk]) -> list[str]:
    """Excerpt texts plus each cited case's title and court, so that naming the court or
    the parties is not counted as an unsupported claim."""
    meta = {f"{c.case_title}. {c.court}" for c in cited}
    return [c.text for c in cited] + sorted(meta)


def apply_guardrails(
    answer: Answer,
    retrieved: list[RetrievedChunk],
    *,
    system_prompt: str,
    claim_checker: ClaimChecker | None,
) -> Answer:
    if answer.status != "answered":
        return answer
    by_id = {c.chunk_id: c for c in retrieved}
    notes = list(answer.notes)

    kept: list[tuple[AnswerSentence, list[RetrievedChunk]]] = []
    for i, s in enumerate(answer.sentences, start=1):
        cited = [by_id[c] for c in s.citations if c in by_id]
        reason = (
            check_has_citation(cited)
            or check_prompt_leak(s.text, system_prompt)
            or check_legal_references(s.text, cited)
            or check_case_attribution(s.text, cited, retrieved)
            or check_outcome(s.text, cited)
        )
        if reason:
            notes.append(f"removed sentence {i}: {reason}")
        else:
            kept.append((s, cited))

    final: list[AnswerSentence] = []
    if kept and claim_checker is not None:
        labels = claim_checker.check([ClaimInput(s.text, _evidence(cited)) for s, cited in kept])
        for (s, _), label in zip(kept, labels, strict=True):
            if label == "unsupported":
                notes.append(f"removed sentence: R21 ({claim_checker.name}): {s.text[:80]!r}")
            else:
                final.append(replace(s, support=label))
    else:
        final = [s for s, _ in kept]

    if not final:
        return replace(
            answer,
            status="abstained",
            sentences=[],
            citations=[],
            message=ABSTAIN_MESSAGE,
            notes=notes,
        )
    used: list[str] = []
    for s in final:
        used.extend(c for c in s.citations if c not in used)
    return replace(
        answer, sentences=final, citations=[citation_out(by_id[c]) for c in used], notes=notes
    )
