"""The ETL run (R1, R5, R6, R7, R10).

For every package folder: validate, then compare a fingerprint with what is stored.
  same fingerprint      -> unchanged, nothing is written
  new or different      -> the case is (re)written in one transaction
  failed validation     -> rejected; a stored older version is left as is
  stored but not found  -> removed only with prune=True

The fingerprint covers the package files, the embedder and the chunker settings, so changing
any of them re-indexes the affected cases.
"""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import Engine, delete, select

from ecourts_rag.etl.chunker import CHUNKER_VERSION, ChunkData, make_chunks
from ecourts_rag.etl.embedder import Embedder
from ecourts_rag.ingest.loader import CasePackage, discover_packages, load_package, paragraph_id
from ecourts_rag.ingest.report import Report
from ecourts_rag.store.db import session_scope
from ecourts_rag.store.models import Case, Chunk, LegalRef, Paragraph
from ecourts_rag.store.models import ListedCitation as ListedCitationRow


@dataclass
class EtlResult:
    inserted: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    report: Report = field(default_factory=Report)


def fingerprint(pkg: CasePackage, embedder: Embedder, min_words: int, max_words: int) -> str:
    key = f"{pkg.content_hash}|{embedder.name}|{CHUNKER_VERSION}|{min_words}|{max_words}"
    return hashlib.sha256(key.encode()).hexdigest()


def _embedding_input(title: str, text: str) -> str:
    # The case title gives each chunk context for cross-case questions.
    return f"{title}\n\n{text}"


def _write_case(
    pkg: CasePackage, chunks: list[ChunkData], embedder: Embedder, fp: str, engine: Engine
) -> None:
    m = pkg.metadata
    vecs = embedder.embed_documents([_embedding_input(m.title, c.text) for c in chunks])

    with session_scope(engine) as s:
        s.execute(delete(Case).where(Case.case_id == m.case_id))
        s.flush()
        s.add(
            Case(
                case_id=m.case_id,
                title=m.title,
                court=m.court,
                bench=m.bench,
                decision_date=m.decision_date,
                case_number=m.case_number,
                neutral_citation=m.neutral_citation,
                case_type=m.case_type.value,
                category=m.category,
                outcome=m.outcome.value,
                statutes=m.statutes,
                language_original=m.language_original,
                translation_method=m.translation_method.value if m.translation_method else None,
                source_url=str(m.source_url),
                summary=m.summary,
                summary_method=m.summary_method,
                sensitive_screen=m.sensitive_screen,
                content_hash=fp,
            )
        )
        s.flush()
        for p in pkg.paragraphs:
            s.add(
                Paragraph(
                    paragraph_id=paragraph_id(m.case_id, p.n), case_id=m.case_id, n=p.n, text=p.text
                )
            )
        s.flush()
        for p in pkg.paragraphs:
            pid = paragraph_id(m.case_id, p.n)
            s.add_all(
                LegalRef(
                    paragraph_id=pid,
                    case_id=m.case_id,
                    kind=r.kind,
                    raw=r.raw,
                    normalised=r.normalised,
                )
                for r in p.refs
            )
        s.add_all(
            ListedCitationRow(
                case_id=m.case_id,
                paragraph=c.paragraph,
                kind=c.kind,
                text=c.text,
                found_in_text=c.found,
            )
            for c in pkg.citations
        )
        s.add_all(
            Chunk(
                chunk_id=c.chunk_id,
                case_id=c.case_id,
                para_from=c.para_from,
                para_to=c.para_to,
                text=c.text,
                context=m.title,
                embedding=vecs[i].tolist(),
                embedder=embedder.name,
            )
            for i, c in enumerate(chunks)
        )


def run_etl(
    engine: Engine,
    cases_dir: Path,
    embedder: Embedder,
    *,
    min_words: int,
    max_words: int,
    prune: bool = False,
) -> EtlResult:
    result = EtlResult()
    with session_scope(engine) as s:
        stored = dict(s.execute(select(Case.case_id, Case.content_hash)).all())

    seen: set[str] = set()
    for folder in discover_packages(cases_dir):
        pkg, report = load_package(folder)
        result.report.extend(report)
        seen.add(folder.name)
        if pkg is None:
            result.rejected.append(folder.name)
            continue
        cid = pkg.metadata.case_id
        fp = fingerprint(pkg, embedder, min_words, max_words)
        if stored.get(cid) == fp:
            result.unchanged.append(cid)
            continue
        chunks = make_chunks(cid, pkg.paragraphs, min_words=min_words, max_words=max_words)
        _write_case(pkg, chunks, embedder, fp, engine)
        (result.updated if cid in stored else result.inserted).append(cid)

    stale = sorted(set(stored) - seen)
    if prune and stale:
        with session_scope(engine) as s:
            s.execute(delete(Case).where(Case.case_id.in_(stale)))
        result.removed = stale
    return result
