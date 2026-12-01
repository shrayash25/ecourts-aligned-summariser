#!/usr/bin/env python3
"""Build the delivery folder: delivery/cases/<id>/ with exactly the three files the
guide asks for (metadata.json, text.en.md, source.pdf).

metadata.json is metadata.draft.json without the review notes (`_notes`). The
working copies in cases/ are left as they are, so the scripts can be rerun and
the notes stay available. Rerun this after any change.

Refuses to write a case that fails the final checks (validate_text.py --final),
and, if the RAG repo is next to this one, runs its loader on the result.

    python finalize.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "delivery" / "cases"
RAG = ROOT.parent / "ecourts-aligned-summariser"


def main() -> None:
    check = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "validate_text.py"), "--final"],
                           capture_output=True, text=True)
    errors = {line.split()[1].rstrip(":") for line in check.stdout.splitlines() if line.startswith("ERROR")}
    if errors:
        print(check.stdout)
        sys.exit(f"{len(errors)} cases fail the final checks; fix them first")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    n = 0
    for d in sorted((ROOT / "cases").iterdir()):
        if not (d / "metadata.draft.json").exists():
            continue
        meta = json.loads((d / "metadata.draft.json").read_text(encoding="utf-8"))
        meta = {k: v for k, v in meta.items() if not k.startswith("_")}
        t = OUT / d.name
        t.mkdir()
        (t / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        shutil.copy2(d / "text.en.md", t / "text.en.md")
        shutil.copy2(d / "source.pdf", t / "source.pdf")
        n += 1
    print(f"{n} cases written to {OUT.relative_to(ROOT)}")

    if (RAG / "src" / "ecourts_rag" / "ingest" / "loader.py").exists():
        sys.path.insert(0, str(RAG / "src"))
        try:
            from ecourts_rag.ingest.loader import load_package
        except ImportError as e:  # pydantic missing
            print(f"RAG loader not run ({e}); install pydantic to run it")
            return
        ok, warnings, problems = 0, 0, []
        for t in sorted(OUT.iterdir()):
            pkg, rep = load_package(t)
            ok += pkg is not None
            warnings += sum(i.severity == "warning" for i in rep.issues)
            problems += [f"{i.case_id} {i.field}: {i.message}" for i in rep.issues if i.severity == "error"]
        print(f"RAG loader: {ok} of {n} load, {warnings} warnings, {len(problems)} errors")
        for p in problems:
            print("  " + p)


if __name__ == "__main__":
    main()
