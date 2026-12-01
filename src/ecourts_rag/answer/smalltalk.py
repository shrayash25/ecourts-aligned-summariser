"""Small talk: greetings, thanks and "what can you do" get a fixed reply, with no search and
no LLM call. A normal chatbot answers these; sending them through retrieval only produces
"not found". Only whole messages that are small talk match, never a question with content.
"""

import re

_GREETING = r"(hi|hii+|hello|hey|hiya|namaste|good (morning|afternoon|evening)|yo)"
_THANKS = r"(thanks|thank you|thank u|thx|ty|cheers|great|ok(ay)?|cool|nice|got it)"
_BYE = r"(bye|goodbye|see you|see ya)"
_HELP = (
    r"(help|what can you do|what do you do|who are you|what are you|how do you work|"
    r"how does this work|what is this|how (do|can) i use (this|you))"
)
_TAIL = r"[\s!.?,]*(there|again|so much|a lot)?[\s!.?,]*"


def _whole(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"^\s*{pattern}{_TAIL}$", re.IGNORECASE)


_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        _whole(_GREETING),
        "Hello! I answer questions about roughly 200 public Indian court judgments, and every "
        "sentence I write links to the paragraph it comes from. You can name a case, for "
        'example "In Sugirtha v. Gowtham, what visitation rights did the father get?", or '
        "open Browse cases and ask about one judgment.",
    ),
    (_whole(_THANKS), "You're welcome. Ask me anything else about the judgments."),
    (_whole(_BYE), "Goodbye. Your chat is saved, so you can come back to it from History."),
    (
        _whole(_HELP),
        "I answer questions about a fixed collection of about 200 public Indian court "
        "judgments: what was decided, why, and what the court said about the facts. I search "
        "the judgments, write a short answer from the paragraphs I find, and check every "
        "sentence against its paragraph before you see it. I can't advise on your own case. "
        "Tip: name the case, or choose one in Browse cases, for the best answers.",
    ),
]


def smalltalk_reply(question: str) -> str | None:
    if len(question) > 60:
        return None
    for pattern, reply in _RULES:
        if pattern.match(question):
            return reply
    return None
