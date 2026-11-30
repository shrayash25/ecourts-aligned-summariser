"""Per-sentence checks after the model answers (R19, R20, R22, R23, R26).

Each check returns None when the sentence passes, or a short reason when it must go.
"""

import re

from ecourts_rag.ingest.citations import CHECKED_KINDS, extract_references
from ecourts_rag.retrieval.search import RetrievedChunk

# --- R19: a sentence must keep at least one valid citation ---------------------------------


def check_has_citation(cited: list[RetrievedChunk]) -> str | None:
    return None if cited else "R19: no valid citation"


# --- R20: every legal reference must be in the cited excerpts ------------------------------


def _ref_keys(text: str) -> set[str]:
    return {
        r.key for r in extract_references(text) if r.kind in CHECKED_KINDS or r.kind == "case_name"
    }


def check_legal_references(sentence: str, cited: list[RetrievedChunk]) -> str | None:
    wanted = _ref_keys(sentence)
    if not wanted:
        return None
    have: set[str] = set()
    for c in cited:
        have |= _ref_keys(c.text)
        have |= _ref_keys(c.case_title)
    missing = sorted(wanted - have)
    if missing:
        return f"R20: reference not in cited excerpts: {', '.join(missing)}"
    return None


# --- R22: a sentence that names a case must cite that case ---------------------------------

_GENERIC_PARTY = re.compile(r"^(the )?(state|union of india|government|commissioner)\b", re.I)


def _words(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


def _party_names(title: str) -> list[str]:
    parties = re.split(r"\s+v(?:s)?\.?\s+", title, maxsplit=1)
    names = []
    for p in parties:
        p = _words(p)
        if len(p.split()) >= 2 and not _GENERIC_PARTY.match(p):
            names.append(p)
    return names


def check_case_attribution(
    sentence: str, cited: list[RetrievedChunk], retrieved: list[RetrievedChunk]
) -> str | None:
    text = f" {_words(sentence)} "
    cited_cases = {c.case_id for c in cited}
    for case_id, title in {(c.case_id, c.case_title) for c in retrieved}:
        if case_id in cited_cases:
            continue
        id_re = rf"(?<![A-Za-z0-9_-]){re.escape(case_id)}(?![A-Za-z0-9_-])"
        mentioned = re.search(id_re, sentence, re.IGNORECASE) is not None or any(
            f" {name} " in text for name in [_words(title), *_party_names(title)]
        )
        if mentioned:
            return f"R22: names case {case_id} but does not cite it"
    return None


# --- R23: a stated outcome must match the case metadata -------------------------------------

_OUTCOME_WORDS = {
    "partly allowed": "partly_allowed",
    "partially allowed": "partly_allowed",
    "allowed": "allowed",
    "dismissed": "dismissed",
    "remanded": "remanded",
}
_SUBJECT = r"\b(appeal|petition|writ petition|complaint|suit|revision|case)\b"
_OUTCOME_RE = re.compile(
    _SUBJECT + r"[^.;]{0,40}?\b(partly allowed|partially allowed|allowed|dismissed|remanded)\b",
    re.I,
)
_CRIMINAL_RE = re.compile(
    r"\b(accused|appellant|respondent|defendant)\b[^.;]{0,40}?\b(was|were|is|are|stands|has been)"
    r"\s+(acquitted|convicted)\b",
    re.I,
)


def stated_outcome(sentence: str) -> str | None:
    m = _OUTCOME_RE.search(sentence)
    if m:
        return _OUTCOME_WORDS[m.group(2).lower()]
    m = _CRIMINAL_RE.search(sentence)
    if m:
        return m.group(3).lower()
    return None


def check_outcome(sentence: str, cited: list[RetrievedChunk]) -> str | None:
    claimed = stated_outcome(sentence)
    if claimed is None:
        return None
    outcomes = {c.case_id: c.outcome for c in cited}
    if len(outcomes) != 1:
        return None  # outcome sentences across several cases are left to the claim check
    ((case_id, actual),) = outcomes.items()
    if claimed != actual:
        return f"R23: says '{claimed}' but {case_id} outcome is '{actual}'"
    return None


# --- R26: the answer must not repeat the system prompt --------------------------------------


def _shingles(text: str, n: int = 8) -> set[tuple[str, ...]]:
    w = _words(text).split()
    return {tuple(w[i : i + n]) for i in range(len(w) - n + 1)}


def check_prompt_leak(sentence: str, system_prompt: str) -> str | None:
    if _shingles(sentence) & _shingles(system_prompt):
        return "R26: repeats the system prompt"
    return None
