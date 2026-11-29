from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

EMBEDDING_DIM = 1024  # bge-m3 output size; the hashing embedder matches it so the schema is fixed.


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://rag:rag@localhost:5433/ecourts_rag"
    test_database_url: str = "postgresql+psycopg://rag:rag@localhost:5433/ecourts_rag_test"

    embedder: Literal["hashing", "bge-m3"] = "hashing"

    chunk_min_words: int = 40
    chunk_max_words: int = 350

    retrieval_candidates: int = 50
    retrieval_top_k: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
