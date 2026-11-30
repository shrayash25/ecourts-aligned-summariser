"""Postgres-backed response cache (R39)."""

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert

from ecourts_rag.store.db import session_scope
from ecourts_rag.store.models import LLMCacheEntry


class PgCache:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def get(self, key: str) -> str | None:
        with session_scope(self.engine) as s:
            return s.scalar(select(LLMCacheEntry.response).where(LLMCacheEntry.key == key))

    def put(self, key: str, model: str, text: str) -> None:
        with session_scope(self.engine) as s:
            s.execute(
                insert(LLMCacheEntry)
                .values(key=key, model=model, response=text)
                .on_conflict_do_nothing(index_elements=["key"])
            )
