"""Read and validate one case package folder (R1, R2, R3, R9, R38).

Folder: cases/<case_id>/
  metadata.json   required
  text.en.md      required
  text.orig.md    required for regional-language cases
  source.pdf      required
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ecourts_rag.ingest.citations import (
    LegalReference,
    extract_references,
    missing_in_translation,
)
from ecourts_rag.ingest.paragraphs import parse_paragraphs
from ecourts_rag.ingest.report import Report
from ecourts_rag.ingest.schema import CaseMetadata
from ecourts_rag.ingest.sensitive import sensitive_markers


@dataclass(frozen=True)
class ParagraphData:
    n: int
    text_en: str
    text_orig: str | None
    refs_en: list[LegalReference]
    refs_orig: list[LegalReference]


@dataclass(frozen=True)
class CasePackage:
    metadata: CaseMetadata
    paragraphs: list[ParagraphData]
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

    en_text = _read_text(folder / "text.en.md", case_id, report)
    orig_path = folder / "text.orig.md"
    orig_text: str | None = None
    if meta.is_regional:
        orig_text = _read_text(orig_path, case_id, report)
    elif orig_path.exists():
        report.add(case_id, "warning", "text.orig.md", "ignored: case language is 'en'")

    if en_text is None or (meta.is_regional and orig_text is None):
        return None, report

    en = parse_paragraphs(en_text)
    for msg in en.errors:
        report.add(case_id, "error", "text.en.md", msg)
    for msg in en.warnings:
        report.add(case_id, "warning", "text.en.md", msg)

    orig_paras: dict[int, str] = {}
    if orig_text is not None:
        orig = parse_paragraphs(orig_text)
        orig_paras = orig.paragraphs
        for msg in orig.errors:
            report.add(case_id, "error", "text.orig.md", msg)
        for msg in orig.warnings:
            report.add(case_id, "warning", "text.orig.md", msg)

        # R3: paragraph n of the translation maps to paragraph n of the original.
        only_en = sorted(set(en.paragraphs) - set(orig_paras))
        only_orig = sorted(set(orig_paras) - set(en.paragraphs))
        if only_en:
            report.add(case_id, "error", "alignment", f"paragraphs only in English: {only_en}")
        if only_orig:
            report.add(case_id, "error", "alignment", f"paragraphs only in original: {only_orig}")

        # R38: legal references in the original must survive translation.
        for n, otext in sorted(orig_paras.items()):
            if n not in en.paragraphs:
                continue
            for ref in missing_in_translation(otext, en.paragraphs[n]):
                report.add(
                    case_id,
                    "error",
                    f"translation.{paragraph_id(case_id, n)}",
                    f"reference '{ref.raw}' ({ref.key}) is missing from the English text",
                )

    # R9: sensitive-content screen.
    markers = sensitive_markers([*en.paragraphs.values(), *orig_paras.values()])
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

    paragraphs = [
        ParagraphData(
            n=n,
            text_en=text,
            text_orig=orig_paras.get(n),
            refs_en=extract_references(text),
            refs_orig=(extract_references(orig_paras[n], regional=True) if n in orig_paras else []),
        )
        for n, text in sorted(en.paragraphs.items())
    ]
    files = [meta_path, folder / "text.en.md", pdf] + ([orig_path] if meta.is_regional else [])
    return CasePackage(meta, paragraphs, _hash_files(files)), report


def discover_packages(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
