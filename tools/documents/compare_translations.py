#!/usr/bin/env python3
"""Score machine translations against the Supreme Court's official English.

For each case, reads work/<id>/<engine>.en.md for each engine given, splits
reference/<id>/official_en.pdf into the same [n] paragraphs, and reports:
  chrf          chrF++ over the paragraphs both have (0-100, higher is better)
  cite_recall   share of the official citations that appear exactly
  num_recall    share of the official numbers (dates, sections, case numbers) that appear

    python compare_translations.py --engines indictrans2 gemini SC-2019-0001 SC-2021-0002
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

from pypdf import PdfReader
from sacrebleu.metrics import CHRF

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_text_en as bt  # noqa: E402

ROOT = bt.ROOT
CITE = re.compile(r"\(\d{4}\)\s*\d+\s*SCC\s*\d+|AIR\s*\d{4}\s*S\.?C\.?\s*\d+|\d{4}\s*INSC\s*\d+|"
                  r"\[\d{4}\]\s*\d+\s*S\.?C\.?R\.?\s*\d+|\d{4}\s*SCC\s*OnLine\s*\w+\s*\d+")
NUM = re.compile(r"\b\d+(?:[./()\-]\d+)+\b|\b\d{3,}\b")


def norm(s: str) -> str:
    return re.sub(r"[\s.]+", "", s).upper()


def official(case_id: str) -> dict[int, str]:
    pages = [p.extract_text() or "" for p in PdfReader(ROOT / "reference" / case_id / "official_en.pdf").pages]
    lines = bt.clean_pages(pages, is_sc=True)
    _, body, _ = bt.split_body(lines, is_sc=True)
    paras, _, _, _ = bt.number_paragraphs(body)
    return {n: bt.join_lines(c) for n, c in paras}


def ours(path: Path) -> dict[int, str]:
    out = {}
    for b in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        m = re.match(r"^\[(\d+)\]\s*(.*)$", b, re.S)
        if m:
            out[int(m.group(1))] = re.sub(r"\s+", " ", m.group(2))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--engines", nargs="+", required=True)
    a = ap.parse_args()
    chrf = CHRF(word_order=2)
    rows = []
    for cid in a.cases:
        ref = official(cid)
        ref_text = " ".join(ref.values())
        cites = {norm(c) for c in CITE.findall(ref_text)}
        nums = set(NUM.findall(ref_text))
        for eng in a.engines:
            p = ROOT / "work" / cid / f"{eng}.en.md"
            if not p.exists():
                continue
            hyp = ours(p)
            common = sorted(set(ref) & set(hyp))
            score = chrf.corpus_score([hyp[n] for n in common], [[ref[n] for n in common]]).score if common else 0
            text = " ".join(hyp.values())
            got_c = {norm(c) for c in CITE.findall(text)}
            got_n = set(NUM.findall(text))
            rows.append({"case_id": cid, "engine": eng, "paragraphs_compared": len(common),
                         "chrf": round(score, 1),
                         "cite_recall": f"{len(cites & got_c)}/{len(cites)}",
                         "num_recall": f"{len(nums & got_n)}/{len(nums)}",
                         "words_vs_official": f"{len(text.split())}/{len(ref_text.split())}"})
    w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    with open(ROOT / "work" / "translation_comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
