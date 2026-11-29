import shutil
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from ecourts_rag.etl.embedder import HashingEmbedder
from ecourts_rag.etl.pipeline import run_etl
from ecourts_rag.store.models import Case, Chunk, LegalRef, Paragraph

pytestmark = pytest.mark.integration
KW: dict[str, Any] = {"min_words": 40, "max_words": 350}


def _all_ids(engine: Engine) -> tuple[list[str], list[str]]:
    with Session(engine) as s:
        paras = list(s.scalars(select(Paragraph.paragraph_id).order_by(Paragraph.paragraph_id)))
        chunks = list(s.scalars(select(Chunk.chunk_id).order_by(Chunk.chunk_id)))
    return paras, chunks


def test_loads_good_cases(engine: Engine, good_cases: Path, embedder: HashingEmbedder):
    r = run_etl(engine, good_cases, embedder, **KW)
    assert sorted(r.inserted) == ["FX-001", "FX-002", "FX-003"]
    assert r.rejected == [] and r.updated == [] and r.unchanged == []
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(Case)) == 3
        assert s.scalar(select(func.count()).select_from(Paragraph)) == 7 + 7 + 6
        # FX-003 is Hindi: every chunk keeps the original text and its embedding.
        orig = s.execute(
            select(Chunk.text_orig, Chunk.embedding_orig).where(Chunk.case_id == "FX-003")
        ).all()
        assert orig and all(t and v is not None for t, v in orig)
        refs = set(s.scalars(select(LegalRef.normalised).where(LegalRef.case_id == "FX-001")))
        assert {"air 1978 sc 597", "article 21", "section 439 crpc"} <= refs


def test_no_chunk_spans_two_cases(engine: Engine, good_cases: Path, embedder: HashingEmbedder):
    run_etl(engine, good_cases, embedder, **KW)
    with engine.connect() as c:
        bad = c.execute(
            text(
                "SELECT ch.chunk_id FROM chunks ch WHERE NOT EXISTS ("
                " SELECT 1 FROM paragraphs p WHERE p.case_id = ch.case_id AND p.n = ch.para_from)"
                " OR NOT EXISTS ("
                " SELECT 1 FROM paragraphs p WHERE p.case_id = ch.case_id AND p.n = ch.para_to)"
                " OR ch.chunk_id NOT LIKE ch.case_id || '#p%'"
            )
        ).all()
    assert bad == []


def test_second_run_changes_nothing(engine: Engine, good_cases: Path, embedder: HashingEmbedder):
    run_etl(engine, good_cases, embedder, **KW)
    before = _all_ids(engine)
    r = run_etl(engine, good_cases, embedder, **KW)
    assert sorted(r.unchanged) == ["FX-001", "FX-002", "FX-003"]
    assert r.inserted == [] and r.updated == []
    assert _all_ids(engine) == before  # R2: IDs are stable across runs


def test_changing_one_package_updates_only_that_case(
    engine: Engine, good_cases: Path, embedder: HashingEmbedder, tmp_path: Path
):
    cases = tmp_path / "cases"
    shutil.copytree(good_cases, cases)
    run_etl(engine, cases, embedder, **KW)
    with Session(engine) as s:
        loaded_at = dict(s.execute(select(Case.case_id, Case.loaded_at)).all())

    f = cases / "FX-002" / "text.en.md"
    f.write_text(
        f.read_text(encoding="utf-8").replace("own costs", "own costs, it is ordered"),
        encoding="utf-8",
    )
    r = run_etl(engine, cases, embedder, **KW)
    assert r.updated == ["FX-002"]
    assert sorted(r.unchanged) == ["FX-001", "FX-003"]
    with Session(engine) as s:
        after = dict(s.execute(select(Case.case_id, Case.loaded_at)).all())
        new_text = s.scalar(select(Paragraph.text_en).where(Paragraph.paragraph_id == "FX-002#p6"))
    assert after["FX-001"] == loaded_at["FX-001"] and after["FX-003"] == loaded_at["FX-003"]
    assert new_text and "it is ordered" in new_text


def test_changing_chunk_settings_reindexes(
    engine: Engine, good_cases: Path, embedder: HashingEmbedder
):
    run_etl(engine, good_cases, embedder, **KW)
    r = run_etl(engine, good_cases, embedder, min_words=1, max_words=350)
    assert sorted(r.updated) == ["FX-001", "FX-002", "FX-003"]


def test_broken_packages_are_rejected_and_others_load(
    engine: Engine,
    good_cases: Path,
    broken_cases: Path,
    embedder: HashingEmbedder,
    tmp_path: Path,
):
    mixed = tmp_path / "mixed"
    shutil.copytree(good_cases, mixed)
    for d in broken_cases.iterdir():
        shutil.copytree(d, mixed / d.name)
    r = run_etl(engine, mixed, embedder, **KW)
    assert sorted(r.inserted) == ["FX-001", "FX-002", "FX-003"]
    assert len(r.rejected) == 7
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(Case)) == 3
    for case in r.rejected:
        assert r.report.has_errors(case)


def test_rejected_update_keeps_stored_version(
    engine: Engine, good_cases: Path, embedder: HashingEmbedder, tmp_path: Path
):
    cases = tmp_path / "cases"
    shutil.copytree(good_cases, cases)
    run_etl(engine, cases, embedder, **KW)
    (cases / "FX-001" / "source.pdf").unlink()
    r = run_etl(engine, cases, embedder, **KW)
    assert r.rejected == ["FX-001"]
    with Session(engine) as s:
        assert s.get(Case, "FX-001") is not None


def test_prune_removes_cases_not_on_disk(
    engine: Engine, good_cases: Path, embedder: HashingEmbedder, tmp_path: Path
):
    cases = tmp_path / "cases"
    shutil.copytree(good_cases, cases)
    run_etl(engine, cases, embedder, **KW)
    shutil.rmtree(cases / "FX-002")
    assert run_etl(engine, cases, embedder, **KW).removed == []
    r = run_etl(engine, cases, embedder, prune=True, **KW)
    assert r.removed == ["FX-002"]
    with Session(engine) as s:
        assert s.get(Case, "FX-002") is None
        assert (
            s.scalar(select(func.count()).select_from(Chunk).where(Chunk.case_id == "FX-002")) == 0
        )
