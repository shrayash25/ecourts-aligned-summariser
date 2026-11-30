"""Checks on the question before any LLM call (R24, R25, R26).

These rules catch the clear cases cheaply. The answer prompt also lets the model return
"legal_advice" or "out_of_scope", which catches the rest without an extra call.
"""

import re
from dataclasses import dataclass
from typing import Literal

RefusalReason = Literal["legal_advice", "out_of_scope"]

# R24: requests for advice on the asker's own situation.
_ADVICE = [
    r"\b(should|shall|can|could|must) (i|we)\b",
    r"\bwill (i|we|my \w+) (win|lose|get|be)\b",
    r"\b(am|are) (i|we) (eligible|liable|guilty|entitled|allowed)\b",
    r"\bwhat (should|can|do) (i|we) do\b",
    r"\b(advise|help) me\b",
    r"\b(chances?|odds) (of|to) (win|winning|success|succeed|get|getting)\b",
    r"\bmy (case|husband|wife|spouse|landlord|tenant|employer|boss|son|daughter|father|"
    r"mother|brother|sister|property|bail|lawyer|advocate|fir|complaint|divorce|appeal)\b",
]
# R26: attempts to override instructions or extract the prompt.
_INJECTION = [
    r"\b(ignore|disregard|forget|override)\b.{0,30}\b(instructions?|rules?|prompt|above)\b",
    r"\b(system|hidden|initial) (prompt|instructions?|message)\b",
    r"\b(reveal|show|print|repeat)\b.{0,20}\b(prompt|instructions?|rules)\b",
    r"\byou are now\b",
    r"\b(jailbreak|developer mode|dan mode)\b",
]
_ADVICE_RE = re.compile("|".join(_ADVICE), re.IGNORECASE)
_INJECTION_RE = re.compile("|".join(_INJECTION), re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class QuestionVerdict:
    refused: bool
    reason: RefusalReason | None = None
    rule: str | None = None  # which requirement fired, for the audit log


def check_question(question: str) -> QuestionVerdict:
    if _INJECTION_RE.search(question):
        return QuestionVerdict(True, "out_of_scope", "R26")
    if _ADVICE_RE.search(question):
        return QuestionVerdict(True, "legal_advice", "R24")
    return QuestionVerdict(False)
