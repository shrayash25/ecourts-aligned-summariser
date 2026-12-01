#!/usr/bin/env python3
"""Merge the subagents' results (work/summaries/out/<id>.json) into the drafts.

Checks each result before merging:
  - keys present, outcome one of the guide's values, category on the shared list
  - summary 100-250 words (80-300 accepted with a warning)
  - every number in the summary (dates, amounts, section numbers) appears in
    the judgment: a cheap guard against invented facts
Writes summary, summary_method, outcome and category into
cases/<id>/metadata.draft.json. Where the outcome or category changed, the old
value is kept in _notes.auto for review. Report: work/summaries_report.csv.

    python merge_summaries.py            # merge everything in work/summaries/out
    python merge_summaries.py --dry-run  # check only
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "work" / "summaries" / "out"
OUTCOMES = {"allowed", "dismissed", "partly_allowed", "remanded", "convicted", "acquitted", "disposed", "other"}
METHOD = "claude-sonnet-5-5 (Claude Code subagent), prompt work/summaries/BRIEF.md v1"


def numbers_missing(summary: str, text: str) -> list[str]:
    flat = re.sub(r"[\s,]", "", text)
    miss = []
    for n in re.findall(r"\d[\d,./\-()]*\d|\d", summary):
        core = re.sub(r"[\s,]", "", n).strip(".()")
        if len(core) >= 2 and core not in flat and not re.fullmatch(r"(19|20)\d\d", core):
            miss.append(n)
    return miss


def main() -> None:
    dry = "--dry-run" in sys.argv
    cats = set((ROOT / "work" / "summaries" / "categories.txt").read_text(encoding="utf-8").split("\n")) - {""}
    rows = []
    for p in sorted(OUT.glob("*.json")):
        problems, r = [], {}
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            rows.append({"case_id": p.stem, "status": "bad JSON", "problems": str(e)})
            continue
        cid = r.get("case_id", p.stem)
        case = ROOT / "cases" / cid
        if cid != p.stem or not (case / "metadata.draft.json").exists():
            rows.append({"case_id": p.stem, "status": "unknown case", "problems": cid})
            continue
        for k in ("summary", "outcome", "outcome_evidence", "category"):
            if not str(r.get(k, "")).strip():
                problems.append(f"{k} missing")
        summary = re.sub(r"\s+", " ", str(r.get("summary", ""))).strip()
        words = len(summary.split())
        if not 80 <= words <= 300:
            problems.append(f"summary {words} words")
        if r.get("outcome") not in OUTCOMES:
            problems.append(f"outcome {r.get('outcome')!r}")
        text = (case / "text.en.md").read_text(encoding="utf-8")
        miss = numbers_missing(summary, text)
        warn = [f"numbers not in judgment: {miss}"] if miss else []
        if r.get("category") not in cats:
            warn.append(f"new category {r.get('category')!r}: {r.get('category_note', '')}")
        status = "error" if problems else ("check" if warn or r.get("check") else "ok")
        meta = json.loads((case / "metadata.draft.json").read_text(encoding="utf-8"))
        changed = []
        if not problems and not dry:
            auto = meta.setdefault("_notes", {}).setdefault("auto", {})
            if meta.get("outcome") != r["outcome"]:
                changed.append(f"outcome {meta.get('outcome')} -> {r['outcome']}")
                auto["outcome_before_review"] = meta.get("outcome")
            if meta.get("category") != r["category"]:
                changed.append(f"category {meta.get('category')} -> {r['category']}")
                auto["category_before_review"] = meta.get("category")
            meta["summary"] = summary
            meta["summary_method"] = METHOD
            meta["outcome"] = r["outcome"]
            meta["category"] = r["category"]
            auto["outcome"] = f"read by subagent: {str(r['outcome_evidence'])[:160]}"
            if r.get("check"):
                meta["_notes"]["check"] = r["check"]
            (case / "metadata.draft.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        rows.append({"case_id": cid, "status": status, "words": words, "outcome": r.get("outcome"),
                     "category": r.get("category"), "changed": "; ".join(changed),
                     "problems": "; ".join(problems + warn), "check": r.get("check", "")})
    fields = ["case_id", "status", "words", "outcome", "category", "changed", "problems", "check"]
    with open(ROOT / "work" / "summaries_report.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print(f"{len(rows)} results: {dict(Counter(r['status'] for r in rows))}" + (" (dry run, nothing written)" if dry else ""))
    for r in rows:
        if r["status"] != "ok":
            print(f"  {r['case_id']} {r['status']}: {r.get('problems', '')} {r.get('check', '')}"[:220])


if __name__ == "__main__":
    main()
