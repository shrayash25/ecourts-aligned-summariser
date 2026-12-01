#!/usr/bin/env python3
"""Replace High Court cases that fail a check (e.g. sensitive) with new picks.

For each case ID given: pick a new judgment from the same High Court bench and
year, screen it on its FULL text (not only the 300-character description),
and put it in cases/<same id>/. The old case folder is moved to
work/removed/<id>/ (nothing is deleted), shortlist.csv gets the new row and
rejected.csv records why the old one went.

After this, rebuild:  build_text_en.py <ids>  and  fill_metadata.py <ids>.

    python replace_cases.py --reason "POCSO / IPC 376 in full text" HC-KAR-2023-0005 ...
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import random
import re
import shutil
import sys
from pathlib import Path

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_shortlist as bs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FULL_SCREEN = re.compile(
    bs.SENSITIVE.pattern + r"|\bsexual (?:intercourse|abuse)\b|\bJuvenile Justice Board\b|\bminor (?:victim|girl|boy)\b",
    re.I)


def read_csv(p: Path) -> tuple[list[str], list[dict]]:
    with open(p, encoding="utf-8") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--reason", required=True)
    ap.add_argument("--min-pages", type=int, default=4)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    fields, short = read_csv(ROOT / "shortlist.csv")
    rfields, rejected = read_csv(ROOT / "rejected.csv")
    used = {r["source_url"] for r in short} | {r.get("url", "") for r in rejected}
    by_id = {r["case_id"]: r for r in short}
    fs = bs.s3fs()
    cache: dict[tuple[str, int], list[dict]] = {}

    for cid in a.cases:
        old = by_id[cid]
        hc = cid.split("-")[1]
        year = int(cid.split("-")[2])
        if (hc, year) not in cache:
            keep = [b for b in bs.HC_BENCHES if b[2] == hc]
            saved, bs.HC_BENCHES = bs.HC_BENCHES, keep
            try:
                cache[(hc, year)] = bs.load_hc(fs, year)
            finally:
                bs.HC_BENCHES = saved
        cands = [c for c in cache[(hc, year)] if c["en_url"] not in used and not bs.SENSITIVE.search(c["screen_text"])]
        rng.shuffle(cands)
        cands.sort(key=lambda c: not c["pref"])  # likely full judgments first
        picked = None
        for c in cands[:60]:
            used.add(c["en_url"])
            data = bs.http_get(c["en_url"])
            if not data or data[:5] != b"%PDF-":
                continue
            try:
                reader = PdfReader(io.BytesIO(data))
                text = "\n".join(p.extract_text() or "" for p in reader.pages)
            except Exception:
                continue
            if len(reader.pages) < a.min_pages or len(text.split()) < 800:
                continue
            m = FULL_SCREEN.search(text)
            if m:
                rejected.append({"bucket": "HC", "reason": f"sensitive in full text: {m.group(0)[:40]}",
                                 "title": c["title"], "url": c["en_url"]})
                continue
            c["case_type"] = bs.guess_case_type(c["type_text"], text[:3000])
            picked = (c, data)
            break
        if not picked:
            print(f"{cid}: no replacement found", file=sys.stderr)
            continue
        c, data = picked

        # move the old case aside, write the new one under the same id
        removed = ROOT / "work" / "removed" / cid
        removed.parent.mkdir(parents=True, exist_ok=True)
        if removed.exists():
            shutil.rmtree(removed)
        shutil.move(str(ROOT / "cases" / cid), str(removed))
        case_dir = ROOT / "cases" / cid
        case_dir.mkdir(parents=True)
        (case_dir / "source.pdf").write_bytes(data)
        meta = bs.build_meta(cid, c, c["en_url"], None)
        notes = {"draft": "Fill every null, confirm case_type/outcome/sensitive_screen, drop this _notes key, then rename to metadata.json.",
                 "outcome_raw": meta.pop("_outcome_raw"), "replaced": f"{old['title']} ({a.reason})"}
        meta.pop("_official_en_url", None)
        meta["_notes"] = notes
        (case_dir / "metadata.draft.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        rejected.append({"bucket": "HC", "reason": f"removed after pick: {a.reason} [{cid}]", "title": old["title"], "url": old["source_url"]})
        new_row = {k: "" for k in fields}
        new_row.update({"case_id": cid, "_bucket": "hc_en", "court": c["court"], "decision_date": c["decision_date"],
                        "case_number": c["case_number"], "case_type": c["case_type"], "_outcome_raw": c["outcome_raw"],
                        "language_original": "en", "title": c["title"], "source_url": c["en_url"]})
        short = [new_row if r["case_id"] == cid else r for r in short]
        print(f"{cid}: replaced '{old['title'][:50]}' with '{c['title'][:50]}' ({c['case_type']}, {len(reader.pages)} pages)",
              file=sys.stderr)

    with open(ROOT / "shortlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(short)
    rf = rfields
    with open(ROOT / "rejected.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rf)
        w.writeheader()
        w.writerows(rejected)


if __name__ == "__main__":
    main()
