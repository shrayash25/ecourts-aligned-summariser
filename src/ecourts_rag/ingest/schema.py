"""Case package metadata (PRD section 4.1)."""

import re
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

CASE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class CaseType(StrEnum):
    criminal = "criminal"
    civil = "civil"
    family = "family"
    constitutional = "constitutional"
    labour = "labour"
    tax = "tax"
    consumer = "consumer"
    service = "service"
    other = "other"


class Outcome(StrEnum):
    allowed = "allowed"
    dismissed = "dismissed"
    partly_allowed = "partly_allowed"
    remanded = "remanded"
    convicted = "convicted"
    acquitted = "acquitted"
    disposed = "disposed"
    other = "other"


class TranslationMethod(StrEnum):
    human = "human"
    machine = "machine"
    machine_post_edited = "machine_post_edited"


class CitationKind(StrEnum):
    case_citation = "case_citation"
    statute = "statute"
    constitution = "constitution"
    other = "other"


class Citation(BaseModel):
    """One citation listed by the documents workstream. For translated cases, taken from the
    original document; `text` is how it is written in the English text."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500)
    kind: CitationKind
    paragraph: int = Field(ge=0)


class CaseMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    case_id: str
    title: str = Field(min_length=1)
    court: str = Field(min_length=1)
    bench: list[str]
    decision_date: date
    case_number: str = Field(min_length=1)
    neutral_citation: str | None = None
    case_type: CaseType
    category: str = Field(min_length=1)
    outcome: Outcome
    statutes: list[str]
    language_original: str = Field(pattern=r"^[a-z]{2,3}$")
    translation_method: TranslationMethod | None = None
    source_url: HttpUrl
    summary: str = Field(min_length=1)
    summary_method: str = Field(min_length=1)
    sensitive_screen: bool
    citations: list[Citation]

    @field_validator("case_id")
    @classmethod
    def _case_id_url_safe(cls, v: str) -> str:
        if not CASE_ID_RE.fullmatch(v):
            raise ValueError("must be 1-64 chars of letters, digits, '_' or '-'")
        return v

    @model_validator(mode="after")
    def _translation_matches_language(self) -> "CaseMetadata":
        is_english = self.language_original == "en"
        if is_english and self.translation_method is not None:
            raise ValueError("translation_method must be null for English cases")
        if not is_english and self.translation_method is None:
            raise ValueError("translation_method is required for translated cases")
        return self

    @property
    def is_translation(self) -> bool:
        return self.language_original != "en"
