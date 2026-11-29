"""Read and validate one case package folder (R1, R2, R9, R38).

Folder: cases/<case_id>/
  metadata.json   required (includes the citation list)
  text.en.md      required: English text; for translated cases, the English translation
  source.pdf      required: the judgment as downloaded

The RAG workstream uses English text only. Any other text file in the folder is ignored.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ecourts_rag.ingest.citations import (
    CHECKED_KINDS,
    LegalReference,
    citation_found_in,
    extract_references,
)
from ecourts_rag.ingest.paragraphs import parse_paragraphs
from ecourts_rag.ingest.report import Report
from ecourts_rag.ingest.schema import CaseMetadata
from ecourts_rag.ingest.sensitive import sensitive_markers


@dataclass(frozen=True)
class ParagraphData:
    n: int
    text: str
    refs: list[LegalReference]


@dataclass(frozen=True)
class ListedCitation:
    """A citation from metadata, with the result of the R38 check."""

    text: str
    kind: str
    paragraph: int
    found: bool


@dataclass(frozen=True)
class CasePackage:
    metadata: CaseMetadata
    paragraphs: list[ParagraphData]
    citations: list[ListedCitation]
    content_hash: str


def paragraph_id(case_id: str, n: int) -> str:
    return f"{case_id}#p{n}"


def _read_text(path: Path, case_id: str, report: Report) -> str | None:
    if not path.is_file():
        report.add(case_id, "error", path.name, "file is missing")
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        report.add(case_id, "error", path.name, "file is not valid UTF-8")
        return None
    if not text.strip():
        report.add(case_id, "error", path.name, "file is empty")
        return None
    return text


def _hash_files(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _check_citations(
    meta: CaseMetadata, paragraphs: dict[int, str], report: Report
) -> list[ListedCitation]:
    """R38: every listed citation should appear in its paragraph. Missing ones are warnings:
    the case still loads, and the report tells the documents workstream what to fix."""
    cid = meta.case_id
    checked: list[ListedCitation] = []
    for c in meta.citations:
        where = f"citations.{paragraph_id(cid, c.paragraph)}"
        if c.paragraph not in paragraphs:
            report.add(cid, "warning", where, f"'{c.text}': paragraph [{c.paragraph}] not found")
            found = False
        else:
            found = citation_found_in(c.text, paragraphs[c.paragraph])
            if not found:
                report.add(
                    cid,
                    "warning",
                    where,
                    f"'{c.text}' is not in paragraph [{c.paragraph}]; check the translation",
                )
        checked.append(ListedCitation(c.text, c.kind.value, c.paragraph, found))

    # Cross-check the other way: references in the text that the list does not have.
    listed_keys: dict[int, set[str]] = {}
    for c in meta.citations:
        keys = {r.key for r in extract_references(c.text)}
        listed_keys.setdefault(c.paragraph, set()).update(keys)
    for n, text in sorted(paragraphs.items()):
        for ref in extract_references(text):
            if ref.kind in CHECKED_KINDS and ref.key not in listed_keys.get(n, set()):
                report.add(
                    cid,
                    "warning",
                    f"citations.{paragraph_id(cid, n)}",
                    f"'{ref.raw}' is in the text but not in the citation list",
                )
    return checked


def load_package(folder: Path) -> tuple[CasePackage | None, Report]:
    """Return the package, or None if it has any error. The report lists every issue."""
    report = Report()
    case_id = folder.name

    meta_path = folder / "metadata.json"
    if not meta_path.is_file():
        report.add(case_id, "error", "metadata.json", "file is missing")
        return None, report
    try:
        raw = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        report.add(case_id, "error", "metadata.json", f"not valid JSON: {e}")
        return None, report
    try:
        meta = CaseMetadata.model_validate(raw)
    except ValidationError as e:
        for err in e.errors():
            loc = ".".join(str(p) for p in err["loc"]) or "(root)"
            report.add(case_id, "error", f"metadata.{loc}", err["msg"])
        return None, report
    if meta.case_id != folder.name:
        report.add(case_id, "error", "metadata.case_id", f"'{meta.case_id}' != folder name")

    pdf = folder / "source.pdf"
    if not pdf.is_file():
        report.add(case_id, "error", "source.pdf", "file is missing")
    elif pdf.read_bytes()[:5] != b"%PDF-":
        report.add(case_id, "error", "source.pdf", "file is not a PDF")

    text_path = folder / "text.en.md"
    text = _read_text(text_path, case_id, report)
    if text is None:
        return None, report

    parsed = parse_paragraphs(text)
    for msg in parsed.errors:
        report.add(case_id, "error", "text.en.md", msg)
    for msg in parsed.warnings:
        report.add(case_id, "warning", "text.en.md", msg)

    # R9: sensitive-content screen.
    markers = sensitive_markers(list(parsed.paragraphs.values()))
    if markers:
        if meta.sensitive_screen:
            report.add(
                case_id,
                "warning",
                "sensitive",
                f"markers {markers}; loaded because sensitive_screen is true",
            )
        else:
            report.add(
                case_id,
                "error",
                "sensitive",
                f"markers {markers}; set sensitive_screen to true only after checking that "
                "protected identities are masked",
            )

    if report.has_errors(case_id):
        return None, report

    citations = _check_citations(meta, parsed.paragraphs, report)
    paragraphs = [
        ParagraphData(n=n, text=t, refs=extract_references(t))
        for n, t in sorted(parsed.paragraphs.items())
    ]
    return CasePackage(
        meta, paragraphs, citations, _hash_files([meta_path, text_path, pdf])
    ), report


def discover_packages(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
