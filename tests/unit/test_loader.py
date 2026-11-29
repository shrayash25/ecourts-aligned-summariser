import json
import shutil
from pathlib import Path

import pytest

from ecourts_rag.ingest.loader import discover_packages, load_package


def _copy(src: Path, tmp_path: Path) -> Path:
    dst = tmp_path / src.name
    shutil.copytree(src, dst)
    return dst


def _edit_meta(folder: Path, **changes: object) -> None:
    p = folder / "metadata.json"
    meta = json.loads(p.read_text(encoding="utf-8"))
    meta.update(changes)
    p.write_text(json.dumps(meta), encoding="utf-8")


def test_good_fixtures_load_without_issues(good_cases: Path):
    for folder in discover_packages(good_cases):
        pkg, report = load_package(folder)
        assert pkg is not None, report.issues
        assert report.issues == [], report.issues
        assert all(c.found for c in pkg.citations)


def test_translated_case_is_english_text_only(good_cases: Path):
    pkg, _ = load_package(good_cases / "FX-003")
    assert pkg is not None and pkg.metadata.is_translation
    assert any(r.key == "section 35" for p in pkg.paragraphs for r in p.refs)


def test_other_text_files_are_ignored(good_cases: Path, tmp_path: Path):
    folder = _copy(good_cases / "FX-003", tmp_path)
    (folder / "text.orig.md").write_text("[1] मूल पाठ", encoding="utf-8")
    pkg, report = load_package(folder)
    assert pkg is not None and report.issues == []


def test_hash_is_stable(good_cases: Path):
    a, _ = load_package(good_cases / "FX-001")
    b, _ = load_package(good_cases / "FX-001")
    assert a is not None and b is not None and a.content_hash == b.content_hash


@pytest.mark.parametrize(
    ("case", "field", "text"),
    [
        ("BR-missing-meta", "metadata.json", "missing"),
        ("BR-bad-enum", "metadata.outcome", ""),
        ("BR-bad-citation", "metadata.citations.0.kind", ""),
        ("BR-no-pdf", "source.pdf", "missing"),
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
    dst = tmp_path / "OTHER-ID"
    shutil.copytree(good_cases / "FX-001", dst)
    pkg, report = load_package(dst)
    assert pkg is None
    assert any(e.field == "metadata.case_id" for e in report.errors_for("OTHER-ID"))


# --- R38: metadata citation list ------------------------------------------------------------


def test_citation_lost_in_translation_is_a_warning_and_case_loads(good_cases: Path, tmp_path: Path):
    folder = _copy(good_cases / "FX-003", tmp_path)
    t = folder / "text.en.md"
    t.write_text(
        t.read_text(encoding="utf-8").replace(
            "under Section 35 of the Consumer Protection Act, 2019", "under the Act"
        ),
        encoding="utf-8",
    )
    pkg, report = load_package(folder)
    assert pkg is not None, "a missing citation must not reject the case"
    assert [c.found for c in pkg.citations] == [False]
    (w,) = [i for i in report.issues if i.field == "citations.FX-003#p1"]
    assert w.severity == "warning" and "check the translation" in w.message


def test_citation_pointing_at_missing_paragraph_is_a_warning(good_cases: Path, tmp_path: Path):
    folder = _copy(good_cases / "FX-002", tmp_path)
    _edit_meta(
        folder, citations=[{"text": "(2012) 1 SCC 656", "kind": "case_citation", "paragraph": 99}]
    )
    pkg, report = load_package(folder)
    assert pkg is not None
    assert any(
        i.severity == "warning" and i.field == "citations.FX-002#p99" and "not found" in i.message
        for i in report.issues
    )


def test_unlisted_citation_in_text_is_a_warning(good_cases: Path, tmp_path: Path):
    folder = _copy(good_cases / "FX-001", tmp_path)
    _edit_meta(folder, citations=[])
    pkg, report = load_package(folder)
    assert pkg is not None
    unlisted = {i.message for i in report.issues if "not in the citation list" in i.message}
    assert any("AIR 1978 SC 597" in m for m in unlisted)
    assert any("Article 21" in m for m in unlisted)
    assert all(i.severity == "warning" for i in report.issues)


def test_wrong_paragraph_number_is_caught(good_cases: Path, tmp_path: Path):
    folder = _copy(good_cases / "FX-001", tmp_path)
    _edit_meta(
        folder, citations=[{"text": "AIR 1978 SC 597", "kind": "case_citation", "paragraph": 5}]
    )  # it is in [3]
    pkg, report = load_package(folder)
    assert pkg is not None and [c.found for c in pkg.citations] == [False]
    fields = {i.field for i in report.issues}
    assert "citations.FX-001#p5" in fields  # listed but not there
    assert "citations.FX-001#p3" in fields  # there but not listed
