#!/usr/bin/env python3
"""Numbered regional-language originals for the Supreme Court regional cases.

For each case with language_original != en and court = Supreme Court:
  * PDFs with a usable text layer (work/sc_regional_textlayer.csv) are read
    with pypdf;
  * the rest are OCR'd with Tesseract (<lang>+eng, 300 dpi). Pages are cached
    in work/<id>/ocr/page-NNN.txt, so reruns only redo missing pages.
Then the text is cleaned and split on the court's own paragraph numbers, as
for the Bihar originals, and written to work/<id>/original.<lang>.md.

The official English version in reference/<id>/official_en.pdf is split the
same way, and the paragraph numbers are compared: English [n] must be the
translation of regional [n].

Needs: tesseract + tesseract-lang (Homebrew), pypdf, pypdfium2.

    python ocr_regional.py                 # all 60
    python ocr_regional.py SC-2021-0002    # some
    python ocr_regional.py --force-ocr ... # OCR even when the text layer is usable
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pypdfium2
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_text_en as bt  # noqa: E402

ROOT = bt.ROOT
TESS = {"hi": "hin", "mr": "mar", "pa": "pan", "te": "tel", "ta": "tam", "ml": "mal",
        "gu": "guj", "bn": "ben", "or": "ori", "kn": "kan", "ur": "urd", "as": "asm"}
DPI = 300
WORKERS = max(2, (os.cpu_count() or 4) - 1)


def native_digits_to_ascii(s: str) -> str:
    """१२ / ൧൨ / ১২ ... -> 12, so paragraph numbers can be matched."""
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in s)


def _ocr_page(png: bytes, lang: str) -> str:
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    r = subprocess.run(["tesseract", "stdin", "stdout", "-l", f"{lang}+eng", "--psm", "3"],
                       input=png, capture_output=True, env=env, check=True)
    return r.stdout.decode("utf-8", "replace")


def ocr_pdf(pdf: Path, lang: str, cache: Path) -> list[str]:
    cache.mkdir(parents=True, exist_ok=True)
    doc = pypdfium2.PdfDocument(str(pdf))
    n = len(doc)
    todo = [i for i in range(n) if not (cache / f"page-{i + 1:03d}.txt").exists()]

    # pdfium is not thread-safe: render serially, OCR in parallel.
    with ThreadPoolExecutor(WORKERS) as ex:
        futures = []
        for i in todo:
            img = doc[i].render(scale=DPI / 72).to_pil().convert("L")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            png = buf.getvalue()
            out = cache / f"page-{i + 1:03d}.txt"
            futures.append(ex.submit(lambda p=png, o=out: o.write_text(_ocr_page(p, lang), encoding="utf-8")))
        for f in futures:
            f.result()
    doc.close()
    return [(cache / f"page-{i + 1:03d}.txt").read_text(encoding="utf-8") for i in range(n)]


def numbered(pages: list[str], expected: list[int]):
    pages = [native_digits_to_ascii(unicodedata.normalize("NFC", p)) for p in pages]
    lines = bt.clean_pages(pages, is_sc=True)
    # The start phrase is translated, so use the longest 1, 2, 3 ... run
    # (the SCR headnotes' own "HELD: 1." runs are shorter).
    head, body, _ = bt.split_body(lines, is_sc=False)
    paras, mode, warnings, intro = bt.number_paragraphs(body)
    if mode != "court":
        paras = []
    # Better: follow the official English numbering, which tolerates OCR misreads.
    if expected:
        tries = [guided(lines, expected, late) for late in (True, False)]
        tries = [t for t in tries if t[0]]
        g_paras, g_warn, g_head = min(tries, key=lambda t: (-round(_coverage(t[0], expected), 2), length_disagreement(t[0]))) if tries else ([], [], [])
        if _coverage(g_paras, expected) >= _coverage(paras, expected) and g_paras:
            return pages, g_head, [], g_paras, "court (English-guided)", g_warn
    if not paras:
        paras, mode, warnings, intro = bt.number_paragraphs(body)
    return pages, head, intro, paras, mode, warnings


# A paragraph number as OCR reads it: "10." can come out as "0.", "11." as "ll.".
OCR_NUM = re.compile(r"^\s*([0-9lI|!]{1,3})\s*[.)](?![0-9])\s*(?=\S)")


def _num_token(line: str) -> str | None:
    m = OCR_NUM.match(line)
    return re.sub(r"[lI|!]", "1", m.group(1)) if m else None


def _fits(tok: str, n: int) -> bool:
    """Token tok can be paragraph n: exact, or n with leading digit(s) dropped."""
    s = str(n)
    return tok == s or (len(tok) < len(s) and s.endswith(tok) and tok != "0" * len(tok)) or (s.endswith("0") and tok == "0")


def guided(lines: list[str], expected: list[int], prefer_late: bool = True):
    """Split lines on the English paragraph numbers. Returns (paras, warnings, start index)."""
    text = [l for l in lines if l != "<<PAGE>>"]
    exp = set(expected)
    cands = [(i, _num_token(l)) for i, l in enumerate(text)]
    cands = [(i, t) for i, t in cands if t is not None]
    # 1. Anchors: the longest chain of exact numbers that rises with the text
    #    (quoted numbered lists and headnote numbers form shorter chains).
    exact = [(i, int(t)) for i, t in cands if t.isdigit() and int(t) in exp]
    if not exact:
        return [], ["English-guided split failed"], []
    length, prev = [1] * len(exact), [-1] * len(exact)
    for x in range(len(exact)):
        for y in range(x):
            if exact[y][1] < exact[x][1] and (length[y] + 1 > length[x] or (prefer_late and length[y] + 1 == length[x])):
                length[x], prev[x] = length[y] + 1, y
    x = max(range(len(exact)), key=lambda k: (length[k], -exact[k][0]))
    chain = []
    while x != -1:
        chain.append(exact[x])
        x = prev[x]
    chain.reverse()
    if len(chain) < 2:
        return [], ["English-guided split failed"], []
    # 2. Between anchors, take misread numbers ("0." for 10) in order.
    hits = []
    bounds = chain + [(len(text), None)]
    for (i0, n0), (i1, n1) in zip(bounds, bounds[1:]):
        hits.append((i0, n0))
        todo = [e for e in expected if e > n0 and (n1 is None or e < n1)]
        for i, t in cands:
            if not todo or i <= i0 or i >= i1:
                continue
            if i <= hits[-1][0]:
                continue
            for j, e in enumerate(todo[:2]):     # allow one unreadable number
                if e >= 10 and _fits(t, e):
                    hits.append((i, e))
                    del todo[:j + 1]
                    break
    start = hits[0][0]
    paras = []
    for j, (i, n) in enumerate(hits):
        end = hits[j + 1][0] if j + 1 < len(hits) else len(text)
        chunk = list(text[i:end])
        chunk[0] = OCR_NUM.sub("", chunk[0], count=1)
        paras.append((n, chunk))
    paras, recovered = _recover(paras, expected)
    missing = sorted(set(expected) - {n for n, _ in paras})
    warnings = [f"not found (text merged into the paragraph before): {missing}"] if missing else []
    if recovered:
        warnings.append(f"number unreadable, split where a paragraph starts: {recovered}")
    return paras, warnings, text[:start]


# A line that starts a paragraph whose number OCR garbled: short token + "." after a sentence end.
GARBLED = re.compile(r"^\s*\S{1,3}\s*[.)](?![0-9])\s+(?=\S)")
SENT_END = re.compile(r"[.।:;”\"’)]\s*$")


def _recover(paras, expected):
    """Paragraph n missing between n-1 and n+1: split n-1 at the first likely start."""
    found = {n for n, _ in paras}
    out, recovered = [], []
    for k, (n, chunk) in enumerate(paras):
        nxt = paras[k + 1][0] if k + 1 < len(paras) else None
        want = n + 1
        if nxt == n + 2 and want in expected and want not in found:
            for i in range(1, len(chunk)):
                if GARBLED.match(chunk[i]) and SENT_END.search(chunk[i - 1]) and not _num_token(chunk[i]) == str(n):
                    out += [(n, chunk[:i]), (want, [GARBLED.sub("", chunk[i], count=1)] + chunk[i + 1:])]
                    recovered.append(want)
                    break
            else:
                out.append((n, chunk))
        else:
            out.append((n, chunk))
    return out, recovered


def _coverage(paras, expected) -> float:
    return len({n for n, _ in paras} & set(expected)) / max(1, len(expected))


def english_numbers(pdf: Path) -> list[int]:
    pages = [p.extract_text() or "" for p in PdfReader(pdf).pages]
    lines = bt.clean_pages(pages, is_sc=True)
    _, body, _ = bt.split_body(lines, is_sc=True)
    paras, mode, _, _ = bt.number_paragraphs(body)
    if mode != "court":
        return []
    EN_WORDS.clear()
    EN_WORDS.update({n: len(" ".join(c).split()) for n, c in paras})
    return [n for n, _ in paras]


EN_WORDS: dict[int, int] = {}   # English paragraph lengths of the case being built


def length_disagreement(paras) -> float:
    """How badly regional paragraph lengths track the English ones (lower is better).

    A wrong split (a quoted "3." taken for paragraph 3) makes one paragraph
    far too short and another far too long against the English.
    """
    import math
    r = [math.log(max(1, len(" ".join(c))) / max(1, EN_WORDS[n])) for n, c in paras if n in EN_WORDS]
    if len(r) < 2:
        return 0.0
    med = sorted(r)[len(r) // 2]
    return sum(abs(x - med) for x in r) / len(r)


def build(case_dir: Path, usable: set[str], force_ocr: bool) -> dict:
    meta = json.loads((case_dir / "metadata.draft.json").read_text(encoding="utf-8"))
    lang = meta["language_original"]
    w = ROOT / "work" / case_dir.name
    w.mkdir(parents=True, exist_ok=True)
    ref = ROOT / "reference" / case_dir.name / "official_en.pdf"
    en = english_numbers(ref) if ref.exists() else []
    if case_dir.name in usable and not force_ocr:
        source = "text layer"
        raw = [p.extract_text() or "" for p in PdfReader(case_dir / "source.pdf").pages]
        result = numbered(raw, en)
        # Some text layers lose the paragraph numbers: try OCR, keep the better.
        if en and len(result[3]) < 0.9 * len(en):
            ocr_result = numbered(ocr_pdf(case_dir / "source.pdf", TESS[lang], w / "ocr"), en)
            if _coverage(ocr_result[3], en) > _coverage(result[3], en):
                source, result = "OCR (text layer lost paragraph numbers)", ocr_result
    else:
        source = "OCR"
        raw = ocr_pdf(case_dir / "source.pdf", TESS[lang], w / "ocr")
        result = numbered(raw, en)
    pages, head, intro, paras, mode, warnings = result

    p0 = [meta["court"].upper(), meta["case_number"], meta["title"],
          f"Decided on {meta['decision_date']}", ("Bench: " + ", ".join(meta["bench"])) if meta["bench"] else ""]
    out = ["\n".join(x for x in p0 if x), ""]
    if intro:
        out += [bt.join_lines(intro), ""]
    for n, chunk in paras:
        text = bt.join_lines(chunk).strip()
        if text:
            out += [f"[{n}] {text}", ""]
    md = "\n".join(out).rstrip() + "\n"
    (w / f"original.{lang}.md").write_text(md, encoding="utf-8")
    if head:
        (w / f"headnotes.{lang}.txt").write_text("\n".join(head) + "\n", encoding="utf-8")

    nums = [n for n, _ in paras]
    if not en:
        match = "no English numbering"
    elif nums == en:
        match = "same"
    else:
        only_r = sorted(set(nums) - set(en))
        only_e = sorted(set(en) - set(nums))
        match = f"differs: regional-only {only_r[:8]} english-only {only_e[:8]}"
    raw_words = sum(len(p.split()) for p in pages)
    return {"case_id": case_dir.name, "lang": lang, "source": source, "pages": len(pages),
            "paragraphs": len(paras), "numbering": mode,
            "first": nums[0] if nums else "", "last": nums[-1] if nums else "",
            "english_last": en[-1] if en else "", "vs_english": match,
            "coverage_pct": round(100 * _coverage(paras, en)) if en else "",
            "length_disagreement": round(length_disagreement(paras), 2) if en else "",
            "raw_words": raw_words, "kept_pct": round(100 * len(md.split()) / max(1, raw_words)),
            "warnings": "; ".join(warnings)}


def main() -> None:
    args = sys.argv[1:]
    force_ocr = "--force-ocr" in args
    wanted = {a for a in args if not a.startswith("--")}
    with open(ROOT / "work" / "sc_regional_textlayer.csv", encoding="utf-8") as f:
        usable = {r["case_id"] for r in csv.DictReader(f) if r["verdict"] == "usable"}
    rows = []
    for d in sorted((ROOT / "cases").iterdir()):
        mp = d / "metadata.draft.json"
        if not mp.exists() or (wanted and d.name not in wanted):
            continue
        meta = json.loads(mp.read_text(encoding="utf-8"))
        if meta["language_original"] == "en" or meta["court"] != "Supreme Court of India":
            continue
        try:
            r = build(d, usable, force_ocr)
        except Exception as e:  # keep going; report the failure
            r = {"case_id": d.name, "lang": meta["language_original"], "warnings": f"FAILED: {type(e).__name__}: {e}"}
        rows.append(r)
        print(f"{d.name} {r.get('lang')}: {r.get('source', '-')}, {r.get('paragraphs', 0)} paras "
              f"({r.get('numbering', '-')}), English last {r.get('english_last', '-')}, {r.get('vs_english', '')[:60]} "
              f"{r.get('warnings', '')[:60]}", file=sys.stderr, flush=True)
    if not wanted:
        fields = list(dict.fromkeys(k for r in rows for k in r))
        with open(ROOT / "work" / "original_regional_report.csv", "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=fields)
            wr.writeheader()
            wr.writerows(rows)


if __name__ == "__main__":
    main()
