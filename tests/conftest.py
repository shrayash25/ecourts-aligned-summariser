from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def good_cases() -> Path:
    return FIXTURES / "cases"


@pytest.fixture
def broken_cases() -> Path:
    return FIXTURES / "broken"
