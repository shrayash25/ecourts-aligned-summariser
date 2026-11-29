import pytest
from pydantic import ValidationError

from ecourts_rag.ingest.schema import CaseMetadata

VALID = {
    "case_id": "C-1",
    "title": "A v. B",
    "court": "Court",
    "bench": [],
    "decision_date": "2024-01-01",
    "case_number": "1",
    "case_type": "civil",
    "category": "x",
    "outcome": "allowed",
    "statutes": [],
    "language_original": "en",
    "source_url": "https://example.org/x",
    "summary": "s",
    "summary_method": "m",
    "sensitive_screen": False,
    "citations": [{"text": "Article 21", "kind": "constitution", "paragraph": 3}],
}


def test_valid():
    assert CaseMetadata.model_validate(VALID).case_id == "C-1"


@pytest.mark.parametrize(
    "changes",
    [
        {"case_id": "has space"},
        {"case_id": "../etc"},
        {"outcome": "won"},
        {"language_original": "English"},
        {"translation_method": "machine"},  # English case must not have one
        {"language_original": "hi"},  # regional case must have one
        {"unknown_field": 1},
        {"title": ""},
        {"citations": [{"text": "Article 21", "kind": "article", "paragraph": 3}]},
        {"citations": [{"text": "Article 21", "kind": "constitution", "paragraph": -1}]},
        {"citations": [{"text": "", "kind": "constitution", "paragraph": 1}]},
        {"citations": [{"text": "A", "kind": "other", "paragraph": 1, "extra": 1}]},
    ],
)
def test_invalid(changes: dict[str, object]):
    with pytest.raises(ValidationError):
        CaseMetadata.model_validate({**VALID, **changes})


def test_translated_case():
    m = CaseMetadata.model_validate(
        {**VALID, "language_original": "hi", "translation_method": "machine"}
    )
    assert m.is_translation


def test_citations_are_required():
    data = {k: v for k, v in VALID.items() if k != "citations"}
    with pytest.raises(ValidationError):
        CaseMetadata.model_validate(data)
