from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field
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
    # LLM_API_KEY wins; GEMINI_API_KEY (the name Google's docs use) is accepted as well.
    llm_api_key: str = Field(
        default="", validation_alias=AliasChoices("LLM_API_KEY", "GEMINI_API_KEY")
    )
    llm_model: str = ""  # required for real calls; no default, so nothing runs by accident
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 4

    # API (local only). Comma-separated origins allowed to call the API from a browser.
    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000"

    # Guardrails
    # R18: abstain when no chunk matched keywords and the best vector similarity is below this.
    # 0.3 is set for the hashing embedder (unrelated questions score ~0.04 on the fixtures).
    # bge-base-en has a different scale: calibrate it on the real corpus with the
    # unanswerable test questions (R32) before relying on it.
    guard_min_similarity: float = 0.3
    # R21: "lexical" (offline, free), "llm_judge" (one extra LLM call per answer), or "off".
    claim_checker: Literal["lexical", "llm_judge", "off"] = "lexical"
    claim_min_overlap: float = 0.6
    # Judge model for claim_checker=llm_judge. Empty values fall back to the LLM_* settings.
    judge_base_url: str = ""
    judge_api_key: str = ""
    judge_model: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
