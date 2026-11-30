"""Chat sessions (R17): start a chat, list chats, read one back, continue it.

Every turn is stored with its full answer, whatever its status, so a chat reads back
exactly as it was shown. The last few turns are given to the model as context only.

Local, single-user: there are no accounts, so all sessions are visible to whoever runs the
API. A hosted deployment would need ownership and a retention rule.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import IntegrityError

from ecourts_rag.answer.models import Answer, Turn
from ecourts_rag.store.db import session_scope
from ecourts_rag.store.models import ChatSession, ChatTurn

HISTORY_TURNS = 3
TITLE_CHARS = 80
NEW_CHAT_TITLE = "New chat"


@dataclass(frozen=True)
class SessionInfo:
    session_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    turn_count: int


@dataclass(frozen=True)
class StoredTurn:
    turn: int
    question: str
    status: str | None
    answer: dict[str, Any] | None
    created_at: datetime


def _title(question: str) -> str:
    q = " ".join(question.split())
    return q if len(q) <= TITLE_CHARS else q[: TITLE_CHARS - 1].rstrip() + "…"


class SessionStore:
    def __init__(self, engine: Engine, history_turns: int = HISTORY_TURNS) -> None:
        self.engine = engine
        self.history_turns = history_turns

    # --- sessions --------------------------------------------------------------------------

    def create(self, title: str = NEW_CHAT_TITLE) -> SessionInfo:
        session_id = uuid.uuid4().hex
        with session_scope(self.engine) as s:
            s.add(ChatSession(session_id=session_id, title=title))
        info = self.info(session_id)
        assert info is not None
        return info

    def exists(self, session_id: str) -> bool:
        with session_scope(self.engine) as s:
            return s.get(ChatSession, session_id) is not None

    def info(self, session_id: str) -> SessionInfo | None:
        with session_scope(self.engine) as s:
            row = s.execute(
                select(ChatSession, func.count(ChatTurn.id))
                .outerjoin(ChatTurn, ChatTurn.session_id == ChatSession.session_id)
                .where(ChatSession.session_id == session_id)
                .group_by(ChatSession.session_id)
            ).first()
            if row is None:
                return None
            sess, n = row
            return SessionInfo(sess.session_id, sess.title, sess.created_at, sess.updated_at, n)

    def recent(self, *, page: int, page_size: int) -> tuple[list[SessionInfo], int]:
        """Most recently used first."""
        with session_scope(self.engine) as s:
            total = s.scalar(select(func.count()).select_from(ChatSession)) or 0
            rows = s.execute(
                select(ChatSession, func.count(ChatTurn.id))
                .outerjoin(ChatTurn, ChatTurn.session_id == ChatSession.session_id)
                .group_by(ChatSession.session_id)
                .order_by(ChatSession.updated_at.desc(), ChatSession.session_id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [
                SessionInfo(x.session_id, x.title, x.created_at, x.updated_at, n) for x, n in rows
            ]
        return items, total

    def turns(self, session_id: str) -> list[StoredTurn]:
        with session_scope(self.engine) as s:
            rows = s.scalars(
                select(ChatTurn).where(ChatTurn.session_id == session_id).order_by(ChatTurn.turn)
            ).all()
            return [StoredTurn(t.turn, t.question, t.status, t.answer, t.created_at) for t in rows]

    # --- context for the model ---------------------------------------------------------------

    def history(self, session_id: str) -> list[Turn]:
        """The last few turns, oldest first, as context for a follow-up question."""
        with session_scope(self.engine) as s:
            rows = s.execute(
                select(ChatTurn.question, ChatTurn.answer_sentences, ChatTurn.status)
                .where(ChatTurn.session_id == session_id)
                .order_by(ChatTurn.turn.desc())
                .limit(self.history_turns)
            ).all()
        return [Turn(q, list(a), st) for q, a, st in reversed(rows)]

    # --- writing -----------------------------------------------------------------------------

    def append(
        self, session_id: str, question: str, answer: dict[str, Any], result: Answer
    ) -> None:
        """Store one turn. Two requests in one chat can race for a turn number: retry once."""
        for attempt in range(2):
            try:
                self._append(session_id, question, answer, result)
                return
            except IntegrityError:
                if attempt == 1:
                    raise

    def _append(
        self, session_id: str, question: str, answer: dict[str, Any], result: Answer
    ) -> None:
        with session_scope(self.engine) as s:
            sess = s.get(ChatSession, session_id)
            if sess is None:  # first question of a chat started by /chat itself
                s.add(ChatSession(session_id=session_id, title=_title(question)))
                s.flush()
            elif sess.title == NEW_CHAT_TITLE:
                sess.title = _title(question)
            last = s.scalar(
                select(func.max(ChatTurn.turn)).where(ChatTurn.session_id == session_id)
            )
            s.add(
                ChatTurn(
                    session_id=session_id,
                    turn=(last or 0) + 1,
                    question=question,
                    answer_sentences=[x.text for x in result.sentences],
                    request_id=result.request_id,
                    status=result.status,
                    answer=answer,
                )
            )
            s.execute(
                update(ChatSession)
                .where(ChatSession.session_id == session_id)
                .values(updated_at=func.now())
            )
