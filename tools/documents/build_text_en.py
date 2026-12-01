#!/usr/bin/env python3
"""Build text.en.md (numbered paragraphs) for the English judgments.

For each case in cases/ whose language_original is "en":
  1. Extract the PDF text layer (pypdf).
  2. Clean it: drop page headers/footers (lines that repeat across pages, page
     numbers, "Page 2 of 12", "- 2 -"), signature stamps, the margin letters
     A-H of Supreme Court Reports, Gujarat's reporting checklist.
  3. Find where the judgment itself starts.
       Supreme Court (SCR): after "The Judgment of the Court was delivered by",
         "The following Order of the Court was passed", or "Judgment / Order of
         the Supreme Court". The SCR headnotes, case-law list and counsel list
         before it are editorial: they go to work/<id>/headnotes.txt, not into
         text.en.md.
       High Courts: at the "JUDGMENT" / "ORDER" heading (or, failing that,
         the first "1." after the counsel/coram lines). Everything before it
         is the cause title and becomes paragraph 0.
  4. Number paragraphs with the court's own numbers ("1.", "1)", "1.The"),
     accepting a number only if it continues the sequence, so numbered quotes
     from other judgments are not mistaken for paragraphs. Sub-paragraphs
     ("12.1", "(a)", "(ii)") stay inside their paragraph on a new line.
     If the court did not number its paragraphs, paragraphs are found from
     the line layout and numbered from [1] (reported as "own numbering").
  5. Join lines broken by the PDF, undo end-of-line hyphenation when the
     joined word is a dictionary word.

Writes cases/<id>/text.en.md and work/text_en_report.csv (one row per case:
paragraph count, numbering, words kept, warnings). Existing text.en.md files
are overwritten.

Needs: pip install pypdf

Usage:
  python3 -I build_text_en.py              # all English cases
  python3 -I build_text_en.py --originals  # Bihar Hindi originals -> work/<id>/original.hi.md
  python3 -I build_text_en.py SC-2021-0012 HC-DEL-2023-0002   # some cases
"""

from __future__ import annotations

import csv
import json
import logging
import re
import sys
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- cleaning

STAMP = re.compile(
    r"Signature Not Verified|Digitally Signed|Signing Date|Signed By|Reason\s*:|"
    r"^\s*\d{1,2}:\d{2}:\d{2}\s*(IST)?\s*$|Downloaded on\s*:|NEUTRAL CITATION|"
    r"^\s*Date\s*:\s*\d{4}\.\d{2}\.\d{2}|^\s*[=_\-*]{5,}\s*$|^\s*\$~\s*\S*\s*$|"
    r"Uploaded on|Verdictum\.in|^\s*VERDICTUM\.IN\s*$|www\.manupatra\.com|^\s*\(?Page \d+ of \d+\)?", re.I)
# SCR running header on odd pages: the judge in brackets, e.g. "[M. R. SHAH, J.]".
SCR_JUDGE = re.compile(r"^\s*\[[A-Z][A-Za-z.\s,]+?,?\s*(?:C\.?\s*)?J\.?\s*\]\s*$")
PAGE_NO = re.compile(
    r"^\s*(?:Page\s*\d+\s*(?:of\s*\d+)?|-\s*\d+\s*-|\d+\s*/\s*\d+|\d+|\[\d+\]|Page No\.?\s*\d+.*|"
    r"\d+\s+SUPREME COURT REPORTS.*|\[\d{4}\]\s+\d+\s+S\.C\.R\.\s*\d*|"
    r"\d+\s+\[\d{4}\]\s+\d+\s+S\.C\.R\.\s*\d*)\s*$", re.I)
SCR_MARGIN = re.compile(r"^\s*[A-H]\s*$")
GUJ_CHECKLIST = re.compile(
    r"Whether Reporters of Local Papers|To be referred to the Reporter|"
    r"Whether their Lordships wish to see|fair copy of the judgment|"
    r"Whether this case involves a substantial question|"
    r"interpretation of the Constitution of India or any order made thereunder|"
    r"^\s*FOR APPROVAL AND SIGNATURE\s*:?\s*$|^\s*\d\s*(Yes|No)?\s*$", re.I)


def norm(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line.strip().lower()))


def _key(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper().replace("VERSUS", "V"))


_JUDGE_TAIL = re.compile(r"\s*\[[A-Z][A-Za-z.\s,]+?,?\s*(?:C\.?\s*)?J\.?\s*\]\s*$")


def _is_running_title(s: str, title_key: str) -> bool:
    """SCR running header: (part of) the case title and/or "[JUDGE, J.]"."""
    rest = _JUDGE_TAIL.sub("", s)
    if not rest.strip():
        return True
    k = _key(rest)
    had_judge = rest != s
    if had_judge and (" v. " in f" {rest} " or " vs. " in f" {rest.lower()} " or len(rest.strip()) <= 40):
        return True
    return bool(title_key) and (len(k) >= 8 or (had_judge and len(k) >= 2)) and k in title_key


def clean_pages(pages: list[str], is_sc: bool, title: str = "") -> list[str]:
    """Remove headers, footers, stamps and margin marks; return lines."""
    page_lines = [[l.rstrip() for l in p.replace("\xa0", " ").split("\n")] for p in pages]
    # Lines that repeat near the top/bottom of many pages are running headers/footers.
    edge: Counter = Counter()
    for lines in page_lines:
        body = [l for l in lines if l.strip() and not STAMP.search(l) and not (is_sc and SCR_MARGIN.match(l))]
        for l in set(norm(x) for x in body[:5] + body[-5:]):
            edge[l] += 1
    n_pages = len(page_lines)
    repeated = {l for l, c in edge.items() if n_pages >= 3 and c >= max(2, 0.4 * n_pages) and len(l) < 160}
    title_key = _key(title) if title else ""
    out: list[str] = []
    for lines in page_lines:
        # Drop stamps and margin letters first, so the page edges are found correctly.
        kept = [l.strip() for l in lines if l.strip() and not STAMP.search(l) and not (is_sc and SCR_MARGIN.match(l))]
        edges = set(range(min(5, len(kept)))) | set(range(max(0, len(kept) - 5), len(kept)))
        for i, s in enumerate(kept):
            if i in edges and (PAGE_NO.match(s) or norm(s) in repeated):
                continue
            if GUJ_CHECKLIST.search(s):
                continue
            if is_sc and (i in edges or _JUDGE_TAIL.search(s)) and _is_running_title(s, title_key):
                continue
            out.append(s)
        out.append("<<PAGE>>")
    return out


# ---------------------------------------------------------- body start

SC_START = re.compile(
    r"(The (Judgment|Order|Judgments|Orders) of the Court (was|were) (delivered|passed) by|"
    r"The following (Judgment|Order) of the Court was (delivered|passed)|"
    r"Judgment\s*/\s*Order of the Supreme Court)", re.I)
HEADING = re.compile(
    r"^\s*(?:COMMON\s+|ORAL\s+|CAV\s+|FINAL\s+)?(?:J\s*U\s*D\s*G\s*(?:E\s*)?M\s*E\s*N\s*T|O\s*R\s*D\s*E\s*R)"
    r"(?:\s*(?:/|&|AND)\s*(?:ORDER|JUDGMENT))?\s*(?:\(.*\))?\s*[:.\-]?\s*$", re.I)
COUNSEL = re.compile(r"Advocates?|Counsel|CORAM|PRESENT\s*:|BEFORE\s*:|for the (Petitioner|Respondent|Appellant)|"
                     r"Through\s*:|Mr\.|Ms\.|Sr\. Adv", re.I)
PARA = re.compile(r"^\s*(\d{1,3})\s*(?:\.(?!\d)|\))\s*(?=\S)")
FIRST_SUB = re.compile(r"^\s*(\d{1,3})\.1\.?\s+(?=[A-Z(“\"‘])")
SUB = re.compile(r"^\s*(?:\(?[a-z]{1,2}\)|\(?[ivx]{1,5}\)|\d{1,3}\.\d{1,2}\.?|[A-Z]\.|[•\-–])\s")


def split_body(lines: list[str], is_sc: bool) -> tuple[list[str], list[str], list[str]]:
    """Return (paragraph-0 lines, body lines, editorial lines left out)."""
    text_lines = [l for l in lines if l != "<<PAGE>>"]
    if is_sc:
        for i, l in enumerate(text_lines):
            if SC_START.search(l):
                # The line(s) after the start phrase hold the judge's name ("M. R. SHAH, J.").
                return [l], text_lines[i + 1:], text_lines[:i]
        return [], text_lines, []
    for i, l in enumerate(text_lines):
        if HEADING.match(l) and i > 3:
            return text_lines[: i + 1], text_lines[i + 1:], []
    # No heading: start at the "1." that begins the longest run 1, 2, 3, ...
    # (cause-title party lists are numbered too, but their runs are shorter).
    best_i, best_len = None, 0
    for i, l in enumerate(text_lines):
        m = PARA.match(l)
        if m and m.group(1) == "1":
            length = _run_length(text_lines[i:])
            if length > best_len:
                best_i, best_len = i, length
    if best_i is not None and best_len >= 3:
        return text_lines[:best_i], text_lines[best_i:], []
    limit = max(10, int(len(text_lines) * 0.25))
    last_counsel = max([i for i, l in enumerate(text_lines[:limit]) if COUNSEL.search(l)], default=-1)
    return text_lines[: last_counsel + 1], text_lines[last_counsel + 1:], []


def _run_length(lines: list[str]) -> int:
    last = 0
    for l in lines:
        m = PARA.match(l)
        if m and last + 1 <= int(m.group(1)) <= last + 2:
            last = int(m.group(1))
    return last


# ------------------------------------------------------ paragraphing

def _words() -> set[str]:
    try:
        return {w.strip().lower() for w in open("/usr/share/dict/words", encoding="utf-8", errors="ignore")}
    except OSError:
        return set()


WORDS = _words()


def join_lines(lines: list[str]) -> str:
    """Join PDF lines into running text; keep sub-paragraph starts on new lines."""
    out = ""
    for l in lines:
        l = re.sub(r"\s+", " ", l).strip()
        if not out:
            out = l
            continue
        if SUB.match(l):
            out += "\n" + l
            continue
        m = re.search(r"([A-Za-z]+)-$", out)
        n = re.match(r"([a-z]+)", l)
        if m and n:
            joined = m.group(1) + n.group(1)
            if joined.lower() in WORDS or not WORDS:
                out = out[:-1] + l          # "compen-" + "sation"
            else:
                out = out + l               # keep real hyphen: "co-" + "operative"
        else:
            out += " " + l
    return out


TOC_LINE = re.compile(r"(?:(?:\.\s?){5,}|…{3,})\s*\d{1,4}\s*$")   # dot leaders + page number


def drop_contents(body: list[str]) -> tuple[list[str], int]:
    """Remove a table of contents (3+ dot-leader lines close together).

    Its numbered entries ("1. Introduction ........ 4") would otherwise be taken
    for the judgment's paragraphs 1, 2, 3 ...
    """
    hits = [i for i, l in enumerate(body) if TOC_LINE.search(l)]
    if len(hits) < 3:
        return body, 0
    # the densest run of dot-leader lines (gaps of at most 6 lines)
    runs, cur = [], [hits[0]]
    for i in hits[1:]:
        if i - cur[-1] <= 6:
            cur.append(i)
        else:
            runs.append(cur)
            cur = [i]
    runs.append(cur)
    run = max(runs, key=len)
    if len(run) < 3:
        return body, 0
    a, b = run[0], run[-1]
    # the entry just before the first leader line may wrap onto two lines
    if a > 0 and PARA.match(body[a - 1]) and not TOC_LINE.search(body[a - 1]):
        a -= 1
    return body[:a] + body[b + 1:], b + 1 - a


def _skipped_comes_later(body: list[str], i: int, missing: int, n: int) -> bool:
    """True if `missing` appears later as a paragraph start, followed by `n` again."""
    seen_missing = False
    for l in body[i + 1:]:
        m = PARA.match(l)
        if not m:
            continue
        k = int(m.group(1))
        if k == missing:
            seen_missing = True
        elif k == n and seen_missing:
            return True
    return False


def number_paragraphs(body: list[str]):
    """Group body lines into (number, lines). Returns (paras, mode, warnings, intro lines)."""
    warnings: list[str] = []
    body, dropped = drop_contents(body)
    if dropped:
        warnings.append(f"table of contents dropped ({dropped} lines)")
    starts: list[tuple[int, int]] = []  # (line index, number)
    keep_num: set[int] = set()          # paragraphs that open with "N.1": keep that text
    last = 0
    for i, l in enumerate(body):
        if l == "<<PAGE>>":
            continue
        m = PARA.match(l)
        if not m:
            # A paragraph with no text of its own starts straight at "6.1".
            s1 = FIRST_SUB.match(l)
            if s1 and last and int(s1.group(1)) == last + 1:
                starts.append((i, last + 1))
                keep_num.add(i)
                last += 1
            continue
        n = int(m.group(1))
        if n == last + 2 and last and _skipped_comes_later(body, i, last + 1, n):
            continue  # a quoted "6." inside paragraph 4: the real 5 and 6 come later
        if (last == 0 and n in (1, 2)) or last + 1 <= n <= last + 2:
            if n == last + 2 and last:
                warnings.append(f"gap: {last} -> {n}")
            starts.append((i, n))
            last = n
    if len(starts) >= 3:
        paras: list[tuple[int, list[str]]] = []
        first_i = starts[0][0]
        intro = [l for l in body[:first_i] if l != "<<PAGE>>"]
        if starts[0][1] == 2 and intro:
            paras.append((1, intro))          # Kerala style: first paragraph unnumbered
            intro = []
        for k, (i, n) in enumerate(starts):
            j = starts[k + 1][0] if k + 1 < len(starts) else len(body)
            chunk = [l for l in body[i:j] if l != "<<PAGE>>"]
            if i not in keep_num:
                chunk[0] = PARA.sub("", chunk[0], count=1)
            paras.append((n, chunk))
        return paras, "court", warnings + (["text before first numbered paragraph added to paragraph 0"] if intro else []), intro
    # Fallback: no court numbering. Break where a line is short and ends a sentence.
    lines = [l for l in body if l != "<<PAGE>>"]
    lengths = sorted(len(l) for l in lines) or [0]
    typical = lengths[int(len(lengths) * 0.75)]
    groups, cur = [], []
    for l in lines:
        cur.append(l)
        if len(l) < 0.7 * typical and re.search(r"[.:;”\"’)।]\s*$", l):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return [(k + 1, g) for k, g in enumerate(groups)], "own", warnings + ["no court paragraph numbers; numbered by layout"], []


# ------------------------------------------------------------- main

def apply_patch(case_id: str, md: str, warnings: list[str]) -> str:
    """Hand fixes from work/manual_patches/<id>.json, e.g. a table that is an image in the PDF.

    {"paragraphs": {"25": "replacement text"}} replaces the text of [25].
    """
    p = ROOT / "work" / "manual_patches" / f"{case_id}.json"
    if not p.exists():
        return md
    for n, text in json.loads(p.read_text(encoding="utf-8"))["paragraphs"].items():
        md, k = re.subn(rf"(?m)^\[{n}\] .*$", lambda _m: f"[{n}] {text}", md, count=1)
        warnings.append(f"paragraph {n} replaced from manual patch" if k else f"manual patch: [{n}] not found")
    return md


def build(case_dir: Path, pdf: Path | None = None) -> dict:
    meta = json.loads((case_dir / "metadata.draft.json").read_text(encoding="utf-8"))
    is_sc = meta["court"] == "Supreme Court of India"
    pages = [p.extract_text() or "" for p in PdfReader(pdf or case_dir / "source.pdf").pages]
    raw_words = sum(len(p.split()) for p in pages)
    lines = clean_pages(pages, is_sc, meta["title"])
    head, body, editorial = split_body(lines, is_sc)
    paras, mode, warnings, intro = number_paragraphs(body)

    # Paragraph 0: cause title. For the SC it is built from the metadata (the
    # report's own title block sits among the headnotes).
    if is_sc:
        p0 = [meta["court"].upper(), meta["case_number"], meta["title"],
              f"Decided on {meta['decision_date']}", ("Bench: " + ", ".join(meta["bench"])) if meta["bench"] else ""]
        p0 += [join_lines(head + intro)] if head or intro else []
        p0_text = "\n".join(x for x in p0 if x)
    else:
        p0_text = "\n".join(re.sub(r"\s+", " ", l).strip() for l in head + intro)

    out = [p0_text.strip(), ""]
    for n, chunk in paras:
        text = join_lines(chunk).strip()
        if not text:
            warnings.append(f"empty paragraph {n}")
            continue
        out.append(f"[{n}] {text}")
        out.append("")
    md = "\n".join(out).rstrip() + "\n"
    md = apply_patch(case_dir.name, md, warnings)
    (case_dir / "text.en.md").write_text(md, encoding="utf-8")
    if editorial:
        w = ROOT / "work" / case_dir.name
        w.mkdir(parents=True, exist_ok=True)
        (w / "headnotes.txt").write_text("\n".join(editorial) + "\n", encoding="utf-8")

    nums = [n for n, _ in paras]
    kept_words = len(md.split())
    cites_raw = len(re.findall(r"\bAIR\s+\d{4}|\(\d{4}\)\s*\d+\s*SCC|\d{4}\s+INSC\s+\d+|\[\d{4}\]\s*\d+\s*S\.?C\.?R", "\n".join(pages)))
    cites_out = len(re.findall(r"\bAIR\s+\d{4}|\(\d{4}\)\s*\d+\s*SCC|\d{4}\s+INSC\s+\d+|\[\d{4}\]\s*\d+\s*S\.?C\.?R", md))
    return {
        "case_id": case_dir.name, "paragraphs": len(paras), "numbering": mode,
        "first": nums[0] if nums else "", "last": nums[-1] if nums else "",
        "raw_words": raw_words, "kept_words": kept_words,
        "kept_pct": round(100 * kept_words / max(1, raw_words)),
        "editorial_words_left_out": sum(len(l.split()) for l in editorial),
        "citations_in_pdf": cites_raw, "citations_in_text": cites_out,
        "warnings": "; ".join(warnings),
    }


def build_original_hi(case_dir: Path) -> dict:
    """Bihar Kruti Dev case: numbered Hindi original in work/<id>/original.hi.md.

    This is the source for translation; it is not delivered (the guide asks for
    English only). Paragraph numbers follow the court's own numbering, so the
    English translation can keep them ([n] in English = [n] in Hindi).
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kruti2unicode as k2u
    raw_pages = [p.extract_text() or "" for p in PdfReader(case_dir / "source.pdf").pages]
    pages = k2u.convert_pages(raw_pages)
    lines = clean_pages(pages, is_sc=False)
    head, body, _ = split_body(lines, is_sc=False)
    paras, mode, warnings, intro = number_paragraphs(body)
    out = ["\n".join(re.sub(r"\s+", " ", l).strip() for l in head + intro).strip(), ""]
    for n, chunk in paras:
        text = join_lines(chunk).strip()
        if text:
            out.append(f"[{n}] {text}")
            out.append("")
    md = "\n".join(out).rstrip() + "\n"
    w = ROOT / "work" / case_dir.name
    w.mkdir(parents=True, exist_ok=True)
    (w / "original.hi.md").write_text(md, encoding="utf-8")
    nums = [n for n, _ in paras]
    return {"case_id": case_dir.name, "paragraphs": len(paras), "numbering": mode,
            "first": nums[0] if nums else "", "last": nums[-1] if nums else "",
            "raw_words": sum(len(p.split()) for p in pages), "kept_words": len(md.split()),
            "kept_pct": round(100 * len(md.split()) / max(1, sum(len(p.split()) for p in pages))),
            "warnings": "; ".join(warnings)}


def main() -> None:
    if sys.argv[1:2] == ["--originals"]:
        rows = []
        for d in sorted((ROOT / "cases").iterdir()):
            mp = d / "metadata.draft.json"
            if mp.exists() and "Kruti" in json.loads(mp.read_text(encoding="utf-8")).get("_notes", {}).get("font", ""):
                r = build_original_hi(d)
                rows.append(r)
                print(f"{d.name}: {r['paragraphs']} paras ({r['numbering']}), {r['kept_pct']}% kept {r['warnings'][:70]}", file=sys.stderr)
        with open(ROOT / "work" / "original_hi_report.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        return
    if sys.argv[1:2] == ["--official"]:
        build_official(set(sys.argv[2:]))
        return
    wanted = set(sys.argv[1:])
    rows = []
    for d in sorted((ROOT / "cases").iterdir()):
        mp = d / "metadata.draft.json"
        if not mp.exists() or (wanted and d.name not in wanted):
            continue
        if json.loads(mp.read_text(encoding="utf-8"))["language_original"] != "en":
            continue
        try:
            r = build(d)
        except Exception as e:  # keep going; report the failure
            r = {"case_id": d.name, "warnings": f"FAILED: {type(e).__name__}: {e}"}
        rows.append(r)
        print(f"{d.name}: {r.get('paragraphs', 0)} paras ({r.get('numbering', '-')}), "
              f"{r.get('kept_pct', 0)}% words kept {r.get('warnings', '')[:80]}", file=sys.stderr)
    (ROOT / "work").mkdir(exist_ok=True)
    fields = ["case_id", "paragraphs", "numbering", "first", "last", "raw_words", "kept_words", "kept_pct",
              "editorial_words_left_out", "citations_in_pdf", "citations_in_text", "warnings"]
    with open(ROOT / "work" / "text_en_report.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


OFFICIAL_METHOD = ("Official English version published by the Supreme Court of India "
                   "(reference/<id>/official_en.pdf); no machine translation")


def build_official(wanted: set[str]) -> None:
    """Supreme Court regional cases: text.en.md from the Court's own English version.

    The regional PDF (source.pdf) is the Court's translation of this English
    judgment, so the [n] numbers match the regional version's paragraphs.
    """
    rows = []
    for d in sorted((ROOT / "cases").iterdir()):
        mp = d / "metadata.draft.json"
        ref = ROOT / "reference" / d.name / "official_en.pdf"
        if not mp.exists() or not ref.exists() or (wanted and d.name not in wanted):
            continue
        meta = json.loads(mp.read_text(encoding="utf-8"))
        if meta["language_original"] == "en" or meta["court"] != "Supreme Court of India":
            continue
        try:
            r = build(d, pdf=ref)
            meta["translation_method"] = OFFICIAL_METHOD
            mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception as e:  # keep going; report the failure
            r = {"case_id": d.name, "warnings": f"FAILED: {type(e).__name__}: {e}"}
        r["lang"] = meta["language_original"]
        rows.append(r)
        print(f"{d.name} {r['lang']}: {r.get('paragraphs', 0)} paras ({r.get('numbering', '-')}), "
              f"{r.get('kept_pct', 0)}% kept, cites {r.get('citations_in_pdf', '-')}->{r.get('citations_in_text', '-')} "
              f"{r.get('warnings', '')[:70]}", file=sys.stderr)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with open(ROOT / "work" / "text_en_official_report.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
