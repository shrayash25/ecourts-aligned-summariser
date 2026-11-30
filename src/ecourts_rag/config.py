from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

EMBEDDING_DIM = 768  # bge-base-en-v1.5 output size; the hashing embedder matches it.


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://rag:rag@localhost:5433/ecourts_rag"
    test_database_url: str = "postgresql+psycopg://rag:rag@localhost:5433/ecourts_rag_test"

    embedder: Literal["hashing", "bge-base-en"] = "hashing"

    chunk_min_words: int = 40
    chunk_max_words: int = 350

    retrieval_candidates: int = 50
    retrieval_top_k: int = 8

    # LLM: any OpenAI-compatible chat endpoint (Gemini, Groq, OpenRouter, ...).
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_api_key: str = ""
    llm_model: str = ""  # required for real calls; no default, so nothing runs by accident
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 4


@lru_cache
def get_settings() -> Settings:
    return Settings()
