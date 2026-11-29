from pathlib import Path

import pytest

from ecourts_rag.ingest.loader import discover_packages, load_package


def test_good_fixtures_load(good_cases: Path):
    loaded = {f.name: load_package(f) for f in discover_packages(good_cases)}
    assert set(loaded) == {"FX-001", "FX-002", "FX-003"}
    for name, (pkg, report) in loaded.items():
        assert pkg is not None, report.issues
        assert not report.has_errors(name)
    pkg3 = loaded["FX-003"][0]
    assert pkg3 is not None
    assert all(p.text_orig for p in pkg3.paragraphs), "regional paragraphs keep the original"
    assert any(r.key == "section 35" for p in pkg3.paragraphs for r in p.refs_orig)


def test_hash_is_stable(good_cases: Path):
    a, _ = load_package(good_cases / "FX-001")
    b, _ = load_package(good_cases / "FX-001")
    assert a is not None and b is not None and a.content_hash == b.content_hash


@pytest.mark.parametrize(
    ("case", "field", "text"),
    [
        ("BR-missing-meta", "metadata.json", "missing"),
        ("BR-bad-enum", "metadata.outcome", ""),
        ("BR-no-pdf", "source.pdf", "missing"),
        ("BR-misaligned", "alignment", "only in English: [5]"),
        ("BR-dropped-cite", "translation.BR-dropped-cite#p1", "section 35"),
        ("BR-sensitive", "sensitive", "POCSO"),
        ("BR-duplicate-para", "text.en.md", "duplicate paragraph number [2]"),
    ],
)
def test_broken_fixture_rejected(broken_cases: Path, case: str, field: str, text: str):
    pkg, report = load_package(broken_cases / case)
    assert pkg is None
    errors = report.errors_for(case)
    assert any(e.field == field and text in e.message for e in errors), errors


def test_folder_name_must_match_case_id(tmp_path: Path, good_cases: Path):
    import shutil

    dst = tmp_path / "OTHER-ID"
    shutil.copytree(good_cases / "FX-001", dst)
    pkg, report = load_package(dst)
    assert pkg is None
    assert any(e.field == "metadata.case_id" for e in report.errors_for("OTHER-ID"))
