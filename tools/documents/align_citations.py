#!/usr/bin/env python3
"""Align each case's `citations` list with the RAG side's own citation extractor.

The RAG loader (ecourts-aligned-summariser, src/ecourts_rag/ingest) warns when a
reference in the text is missing from the list, or a listed citation is not
found in its paragraph. This script uses that same extractor so the two agree:

  * keeps the entries from fill_metadata.py that the loader's matcher finds in
    their paragraph (this keeps reporters the extractor does not parse, such as
    KLT, ELT or ILR);
  * drops entries the matcher cannot find;
  * adds one entry for every reference the extractor sees in a paragraph that
    the list does not cover (sections without a stated act included).

Run after fill_metadata.py:

    python align_citations.py                       # all cases
    python align_citations.py --repo ../ecourts-aligned-summariser SC-2019-0002
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIND = {"air": "case_citation", "scc": "case_citation", "scc_online": "case_citation", "scr": "case_citation",
        "neutral": "case_citation", "section": "statute", "article": "constitution"}


def paragraphs(md: str) -> dict[int, str]:
    out: dict[int, str] = {}
    cur = 0
    for block in re.split(r"\n\s*\n", md.strip()):
        m = re.match(r"^\[(\d+)\]\s*(.*)$", block, re.S)
        if m:
            cur = int(m.group(1))
            out[cur] = m.group(2)
        else:
            out[cur] = (out.get(cur, "") + "\n" + block).strip()
    return out


def readable(ref) -> str:
    """'section 302 ipc' -> 'Section 302 IPC'; case citations keep their raw text."""
    if ref.kind == "section":
        parts = ref.normalised.split(" ", 2)
        num = re.sub(r"^(\d+)([a-z]+)", lambda m: m[1] + m[2].upper(), parts[1])  # 25f -> 25F
        return "Section " + num + (" " + parts[2].upper() if len(parts) > 2 else "")
    if ref.kind == "article":
        return "Article " + ref.normalised.split(" ", 1)[1]
    return re.sub(r"\s+", " ", ref.raw).strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--repo", default=str(ROOT.parent / "ecourts-aligned-summariser"))
    a = ap.parse_args()
    sys.path.insert(0, str(Path(a.repo) / "src"))
    from ecourts_rag.ingest.citations import CHECKED_KINDS, citation_found_in, extract_references

    kept = dropped = added = 0
    for d in sorted((ROOT / "cases").iterdir()):
        mp = d / "metadata.draft.json"
        if not (d / "text.en.md").exists() or not mp.exists() or (a.cases and d.name not in a.cases):
            continue
        meta = json.loads(mp.read_text(encoding="utf-8"))
        paras = paragraphs((d / "text.en.md").read_text(encoding="utf-8"))
        new, covered = [], {}
        for c in meta["citations"]:
            p = paras.get(c["paragraph"])
            if p is not None and citation_found_in(c["text"], p):
                new.append(c)
                covered.setdefault(c["paragraph"], set()).update(r.key for r in extract_references(c["text"]))
                kept += 1
            else:
                dropped += 1
        for n, text in sorted(paras.items()):
            for ref in extract_references(text):
                if ref.kind not in CHECKED_KINDS or ref.key in covered.get(n, set()):
                    continue
                new.append({"text": readable(ref), "kind": KIND[ref.kind], "paragraph": n})
                covered.setdefault(n, set()).add(ref.key)
                added += 1
        new.sort(key=lambda c: (c["paragraph"], c["kind"], c["text"]))
        meta["citations"] = new
        mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"kept {kept}, dropped {dropped}, added {added}", file=sys.stderr)


if __name__ == "__main__":
    main()
