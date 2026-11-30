"""Chat sessions for follow-up questions (R17). Only the last few turns are used."""

from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError

from ecourts_rag.answer.models import Answer, Turn
from ecourts_rag.store.db import session_scope
from ecourts_rag.store.models import ChatTurn

HISTORY_TURNS = 3


class SessionStore:
    def __init__(self, engine: Engine, history_turns: int = HISTORY_TURNS) -> None:
        self.engine = engine
        self.history_turns = history_turns

    def history(self, session_id: str) -> list[Turn]:
        with session_scope(self.engine) as s:
            rows = s.execute(
                select(ChatTurn.question, ChatTurn.answer_sentences)
                .where(ChatTurn.session_id == session_id)
                .order_by(ChatTurn.turn.desc())
                .limit(self.history_turns)
            ).all()
        return [Turn(q, list(a)) for q, a in reversed(rows)]

    def append(self, session_id: str, question: str, answer: Answer) -> None:
        # Two requests in one session can race for the same turn number; retry once.
        for attempt in range(2):
            try:
                self._append(session_id, question, answer)
                return
            except IntegrityError:
                if attempt == 1:
                    raise

    def _append(self, session_id: str, question: str, answer: Answer) -> None:
        with session_scope(self.engine) as s:
            last = s.scalar(
                select(func.max(ChatTurn.turn)).where(ChatTurn.session_id == session_id)
            )
            s.add(
                ChatTurn(
                    session_id=session_id,
                    turn=(last or 0) + 1,
                    question=question,
                    answer_sentences=[x.text for x in answer.sentences],
                )
            )
