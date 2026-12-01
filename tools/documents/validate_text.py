#!/usr/bin/env python3
"""Check text.en.md and the metadata against the guide's loader rules (sections 3-8).

Errors (case would not load): missing/empty/non-UTF-8 text.en.md; a paragraph
number repeated or out of order; an empty paragraph; translation_method set
for an English case or missing for a regional one.
Warnings: no [n] markers; gaps in numbering.

    python validate_text.py            # all cases that have text.en.md
    python validate_text.py --final    # also require summary etc. (before renaming to metadata.json)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARK = re.compile(r"^\[(\d+)\]", re.M)


FIELDS = ["case_id", "title", "court", "bench", "decision_date", "case_number", "neutral_citation", "case_type",
          "category", "outcome", "statutes", "language_original", "translation_method", "source_url", "summary",
          "summary_method", "sensitive_screen", "citations"]
CASE_TYPES = {"criminal", "civil", "family", "constitutional", "labour", "tax", "consumer", "service", "other"}
OUTCOMES = {"allowed", "dismissed", "partly_allowed", "remanded", "convicted", "acquitted", "disposed", "other"}
KINDS = {"case_citation", "statute", "constitution", "other"}
FINAL = "--final" in sys.argv


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def check_meta(d: Path, meta: dict, text: str) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    fields = [k for k in meta if not k.startswith("_")]
    if set(fields) != set(FIELDS):
        errors.append(f"fields: missing {sorted(set(FIELDS) - set(fields))} extra {sorted(set(fields) - set(FIELDS))}")
    if meta.get("case_id") != d.name:
        errors.append("case_id differs from folder name")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(meta.get("decision_date"))):
        errors.append("decision_date not YYYY-MM-DD")
    if meta.get("case_type") not in CASE_TYPES:
        errors.append(f"case_type {meta.get('case_type')!r}")
    if meta.get("outcome") not in OUTCOMES:
        (errors if FINAL else warnings).append(f"outcome {meta.get('outcome')!r}")
    if meta.get("translation_method") not in (None, "machine", "machine_post_edited", "human"):
        errors.append(f"translation_method {meta.get('translation_method')!r}")
    if not str(meta.get("source_url", "")).startswith(("http://", "https://")):
        errors.append("source_url")
    if not isinstance(meta.get("bench"), list) or not isinstance(meta.get("statutes"), list):
        errors.append("bench/statutes must be lists")
    if not isinstance(meta.get("sensitive_screen"), bool):
        errors.append("sensitive_screen must be true/false")
    for k in ("category", "summary", "summary_method"):
        if not meta.get(k):
            (errors if FINAL else warnings).append(f"{k} empty")
    if meta.get("summary"):
        n = len(meta["summary"].split())
        if not 80 <= n <= 300:
            warnings.append(f"summary is {n} words (guide: about 100-250)")
    paras = {}
    cur = 0
    for block in re.split(r"\n\s*\n", text):
        m = re.match(r"^\[(\d+)\]", block)
        if m:
            cur = int(m.group(1))
        paras[cur] = paras.get(cur, "") + " " + block
    for c in meta.get("citations") or []:
        if set(c) != {"text", "kind", "paragraph"} or c["kind"] not in KINDS:
            errors.append(f"bad citation entry {c}")
            continue
        if c["paragraph"] not in paras:
            warnings.append(f"citation {c['text']!r} points to missing paragraph {c['paragraph']}")
        elif c["kind"] == "case_citation" and norm(c["text"]) not in norm(paras[c["paragraph"]]):
            warnings.append(f"citation {c['text']!r} not found in paragraph {c['paragraph']}")
    return errors, warnings


def check(d: Path) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    p = d / "text.en.md"
    meta = json.loads((d / "metadata.draft.json").read_text(encoding="utf-8"))
    try:
        text = p.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return ["text.en.md missing"], []
    except UnicodeDecodeError:
        return ["text.en.md not UTF-8"], []
    if not text.strip():
        return ["text.en.md empty"], []
    nums = [int(n) for n in MARK.findall(text)]
    if not nums:
        warnings.append("no [n] markers")
    for a, b in zip(nums, nums[1:]):
        if b <= a:
            errors.append(f"number {b} after {a} (repeated or out of order)")
        elif b > a + 1:
            warnings.append(f"gap {a} -> {b}")
    for m in re.finditer(r"^\[(\d+)\][ \t]*(?:\n\s*\n|\n?\Z)", text, re.M):
        errors.append(f"empty paragraph [{m.group(1)}]")
    regional = meta["language_original"] != "en"
    if regional and not meta.get("translation_method"):
        errors.append("translation_method missing for a regional case")
    if not regional and meta.get("translation_method"):
        errors.append("translation_method set for an English case")
    e2, w2 = check_meta(d, meta, text)
    return errors + e2, warnings + w2


def main() -> None:
    n_ok = n_err = n_warn = n_missing = 0
    for d in sorted((ROOT / "cases").iterdir()):
        if not (d / "metadata.draft.json").exists():
            continue
        if not (d / "text.en.md").exists():
            n_missing += 1
            continue
        errors, warnings = check(d)
        if errors:
            n_err += 1
            print(f"ERROR {d.name}: {'; '.join(errors)}")
        elif warnings:
            n_warn += 1
            print(f"warn  {d.name}: {'; '.join(warnings)}")
        else:
            n_ok += 1
    print(f"\n{n_ok} clean, {n_warn} with warnings, {n_err} with errors; {n_missing} cases have no text.en.md")
    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()
