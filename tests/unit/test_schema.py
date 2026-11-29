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
    ],
)
def test_invalid(changes: dict[str, object]):
    with pytest.raises(ValidationError):
        CaseMetadata.model_validate({**VALID, **changes})


def test_regional_with_translation_method():
    m = CaseMetadata.model_validate(
        {**VALID, "language_original": "hi", "translation_method": "machine"}
    )
    assert m.is_regional
