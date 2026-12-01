#!/usr/bin/env python3
"""Pull district-court judgments originally written in Hindi (Bihar).

Source: s3://indian-district-court-judgments (public, CC-BY-4.0, mirrored from
services.ecourts.gov.in). At the time of writing only one Bihar court has PDFs
there: Civil Court, Araria, 2020-2025 (about 2.5 GB of tar archives).

Most of these PDFs are typed in the legacy Kruti Dev font: the Hindi text comes
out as Latin gibberish ("U;k;ky;" = "न्यायालय"). It must be converted to Unicode
before reading, screening by eye, or translating.

How it works, per year (no archive is saved to disk; both are streamed):
  1. Stream metadata.tar: keep final orders whose case type is not bail and
     whose acts/sections, case type and eCourts "hide party name" flag pass the
     sensitive screen (rape, POCSO, juvenile, sexual offences).
  2. Stream data.tar: for those cases only, keep PDFs with >= --min-pages pages
     whose text is Hindi (Kruti Dev or Unicode Devanagari).
  Candidates are saved under .cache/bihar/ so the final pick can be re-run
  offline with --offline.
  3. Pick --count cases, spread over case types and years, into
     cases/<case_id>/source.pdf + metadata.draft.json.

Needs: pip install pypdf

Usage:
  python3 -I fetch_bihar_hindi.py                 # scan all years, pick 20
  python3 -I fetch_bihar_hindi.py --years 2023 --max-mb 150   # quick test
  python3 -I fetch_bihar_hindi.py --offline --count 30        # re-pick from cache
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import random
import re
import shutil
import sys
import tarfile
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    sys.exit("pypdf is required: pip install pypdf")

import logging

logging.getLogger("pypdf").setLevel(logging.ERROR)

BUCKET = "https://indian-district-court-judgments.s3.ap-south-1.amazonaws.com"
STATE, DISTRICT, COMPLEX = "8", "24", "1080060"
COURT_NAME = "Civil Court, Araria, Bihar"
CASE_PREFIX = "DC-BR-ARA"
USER_AGENT = "ecourts-corpus-builder/0.1 (research prototype)"

BAIL = re.compile(r"bail", re.I)
# Case types heard by special courts for children (POCSO / juvenile).
SENSITIVE_TYPE = re.compile(r"child|juvenile|pocso|j\.?\s?j\.?\s?b", re.I)
# Hard exclusions: offences whose victims' identities the law protects (guide section 6).
SENSITIVE = re.compile(
    r"\b376\s*\(?[A-Z]{0,2}\)?|\b228A\b|POCSO|P\.?\s?O\.?\s?C\.?\s?S\.?\s?O|"
    r"Protection of Children from Sexual|Juvenile|child in conflict|Immoral Traffic|"
    r"Sexual Harassment|\brape\b|Indecent Representation|"
    r"Bharatiya Nyaya Sanhita.{0,80}\b(6[3-9]|7[0-9])\b",
    re.I,
)
# Kept, but flagged for a manual check: IPC 354/509 (modesty) appear in many
# ordinary assault complaints and are not covered by the identity bar.
CHECK = re.compile(r"\b354\s*\(?[A-D]?\)?|\b509\b", re.I)
# Common Hindi words as they come out of a Kruti Dev PDF, plus a few legal words.
KRUTI = re.compile(r"(?<![A-Za-z])(ds|dk|dh|esa|gS|vkSj|fd|ls|us|;g|U;k;ky;|vfHk;qDr|okn|xokg|/kkjk)(?![A-Za-z])")
# Sensitive words in Kruti Dev: बलात्कार, पीड़िता, पॉक्सो, लैंगिक.
KRUTI_SENSITIVE = re.compile(r"cykRdkj|ihfM\+rk|ikWDlks|ySafxd")
ENGLISH = re.compile(r"\b(the|of|and|court|is|was|that|accused)\b", re.I)
DEVANAGARI = re.compile(r"[ऀ-ॿ]")

TYPE_RULES = [
    ("family", re.compile(r"maint|matrimon|divorce|family|guardian|125", re.I)),
    ("criminal", re.compile(r"cri|cr\.|sessions?|s\.?\s?tr|complaint|excise|g\.?\s?r\b|spl|special|police|"
                            r"N\.?D\.?P\.?S|arms|penal|IPC|appeal.*cr", re.I)),
    ("labour", re.compile(r"labour|workm|industrial", re.I)),
    ("consumer", re.compile(r"consumer", re.I)),
    ("civil", re.compile(r"title|suit|money|evict|claim|m\.?a\.?c|probate|succession|execution|"
                         r"civil|partition|misc", re.I)),
]

OUTCOME_RULES = [
    ("acquitted", re.compile(r"acquit", re.I)),
    ("convicted", re.compile(r"convict", re.I)),
    ("partly_allowed", re.compile(r"part", re.I)),
    ("disposed", re.compile(r"withdraw|compromise|settle|abate|default|not press|disposed|transfer|lok adalat", re.I)),
    ("remanded", re.compile(r"remand", re.I)),
    ("dismissed", re.compile(r"dismiss|reject", re.I)),
    ("allowed", re.compile(r"allow|decree|grant|award", re.I)),
]

TAG = re.compile(r"<[^>]+>")


def clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", s or ""))).strip()


def guess(rules, text: str, default: str) -> str:
    for name, pat in rules:
        if pat.search(text):
            return name
    return default


def open_stream(url: str, max_bytes: int | None):
    headers = {"User-Agent": USER_AGENT}
    if max_bytes:
        headers["Range"] = f"bytes=0-{max_bytes - 1}"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)


def iter_tar(url: str, max_bytes: int | None):
    """Yield (name, bytes) from a remote uncompressed tar, streaming."""
    with open_stream(url, max_bytes) as resp:
        tf = tarfile.open(fileobj=resp, mode="r|")
        try:
            for m in tf:
                if not m.isfile():
                    continue
                f = tf.extractfile(m)
                if f is None:
                    continue
                yield m.name, f.read()
        except (tarfile.ReadError, EOFError, OSError):
            return  # truncated by --max-mb, or end of stream


def tar_url(kind: str, year: int) -> str:
    folder = "data" if kind == "data" else "metadata"
    return f"{BUCKET}/{folder}/tar/year={year}/state={STATE}/district={DISTRICT}/complex={COMPLEX}/{kind}.tar"


def scan_metadata(year: int, max_bytes: int | None, rejected: list[dict]) -> dict[str, dict]:
    """Return {pdf basename: case info} for non-bail, non-sensitive final orders."""
    wanted: dict[str, dict] = {}
    n = 0
    for name, data in iter_tar(tar_url("metadata", year), max_bytes):
        if not name.endswith(".json"):
            continue
        n += 1
        try:
            d = json.loads(data)
        except json.JSONDecodeError:
            continue
        h = d.get("history") or {}
        s = d.get("case_summary") or {}
        ctype = s.get("case_type") or h.get("type_name") or ""
        finals = [o for o in (d.get("orders") or {}).get("final_orders", []) if o.get("pdf_filename")]
        if not finals or BAIL.search(ctype):
            continue
        acts = clean(h.get("act"))
        screen = f"{ctype} {acts} {' '.join(str(h.get(f'under_sec{i}') or '') for i in range(1, 5))}"
        cino = s.get("cino") or h.get("cino") or ""
        if SENSITIVE.search(screen) or SENSITIVE_TYPE.search(ctype) or "Y" in (h.get("hide_pet_name"), h.get("hide_res_name"), h.get("hide_partyname_est")):
            rejected.append({"year": year, "cino": cino, "case_type": ctype, "reason": "sensitive (acts/case type/hidden names)"})
            continue
        o = finals[-1]
        pdf = o["pdf_filename"].strip("/").replace("/", "_")  # orders/2023/X_1.pdf -> orders_2023_X_1.pdf
        wanted[pdf] = {
            "year": year, "cino": cino, "case_type_ecourts": ctype,
            "case_number": f"{ctype} No. {h.get('reg_no') or s.get('case_number')} of {h.get('reg_year') or s.get('reg_year')}",
            "pet": clean(h.get("pet_name") or s.get("petitioner", "").split("Vs")[0]),
            "res": clean(h.get("res_name")),
            "judge": clean(s.get("court_number_and_judge")),
            "decision_date": h.get("date_of_decision") or None,
            "disposal": clean(h.get("disp_name")),
            "acts": acts.replace("Under Act(s) Under Section(s)", "").strip(),
            "member": pdf,
            "check": "IPC 354/509 listed: confirm no victim is named" if CHECK.search(screen) else "",
        }
    print(f"  {year}: {n} metadata records, {len(wanted)} non-bail final orders kept", file=sys.stderr)
    return wanted


def scan_pdfs(year: int, wanted: dict[str, dict], max_bytes: int | None, min_pages: int,
              cache: Path, rejected: list[dict]) -> list[dict]:
    found = []
    for name, data in iter_tar(tar_url("data", year), max_bytes):
        base = name.rsplit("/", 1)[-1]
        info = wanted.get(base)
        if info is None:
            continue
        try:
            reader = PdfReader(io.BytesIO(data))
            pages = len(reader.pages)
            text = "".join((p.extract_text() or "") for p in reader.pages[: min(3, pages)])
        except Exception:
            rejected.append({"year": year, "cino": info["cino"], "case_type": info["case_type_ecourts"], "reason": "unreadable PDF"})
            continue
        if pages < min_pages:
            continue  # short order, not a judgment; not logged (there are thousands)
        kruti, eng, deva = len(KRUTI.findall(text)), len(ENGLISH.findall(text)), len(DEVANAGARI.findall(text))
        if deva > 50:
            script = "unicode"
        elif kruti > max(eng, 10):
            script = "kruti_dev"
        else:
            rejected.append({"year": year, "cino": info["cino"], "case_type": info["case_type_ecourts"],
                             "reason": "not Hindi (English or scanned)"})
            continue
        if KRUTI_SENSITIVE.search(text) or SENSITIVE.search(text):
            rejected.append({"year": year, "cino": info["cino"], "case_type": info["case_type_ecourts"], "reason": "sensitive words in text"})
            continue
        path = cache / f"{year}_{base}"
        path.write_bytes(data)
        found.append(info | {"pages": pages, "script": script, "cache_file": path.name})
    print(f"  {year}: {len(found)} Hindi judgments with >= {min_pages} pages", file=sys.stderr)
    return found


def pick(cands: list[dict], count: int, seed: int, allow_unicode: bool = False) -> list[dict]:
    rng = random.Random(seed)
    cands = [c for c in cands if not SENSITIVE_TYPE.search(c["case_type_ecourts"])]
    # "Unicode" PDFs here have broken character maps (तिथि comes out as वतवि) and
    # would need OCR; Kruti Dev PDFs extract cleanly and convert with kruti2unicode.
    if not allow_unicode:
        cands = [c for c in cands if c["script"] == "kruti_dev"]
    for c in cands:
        c["case_type"] = guess(TYPE_RULES, f"{c['case_type_ecourts']} {c['acts']}", "other")
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in cands:
        groups[c["case_type_ecourts"]].append(c)
    for g in groups.values():
        rng.shuffle(g)
        g.sort(key=lambda c: -c["pages"] // 10)  # prefer longer judgments, roughly
    # Round-robin over eCourts case types. The 30% cap per guide type is soft:
    # Bihar is mostly criminal, and the rest of the corpus can balance it.
    order = []
    while any(groups.values()):
        for k in sorted(groups):
            if groups[k]:
                order.append(groups[k].pop(0))
    cap = max(1, int(count * 0.30))
    picked, spare, types = [], [], Counter()
    for c in order:
        if len(picked) >= count:
            break
        if types[c["case_type"]] < cap:
            picked.append(c)
            types[c["case_type"]] += 1
        else:
            spare.append(c)
    picked += spare[: count - len(picked)]
    return picked


def to_iso(d: str | None) -> str | None:
    if not d:
        return None
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", d) or None
    if m:
        return d
    m = re.fullmatch(r"(\d\d)-(\d\d)-(\d{4})", d)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def write_case(c: dict, case_id: str, out: Path, cache: Path) -> None:
    d = out / "cases" / case_id
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cache / c["cache_file"], d / "source.pdf")
    meta = {
        "case_id": case_id,
        "title": f"{c['pet']} v. {c['res']}" if c["res"] else c["pet"],
        "court": COURT_NAME,
        "bench": [],
        "decision_date": to_iso(c["decision_date"]),
        "case_number": c["case_number"],
        "neutral_citation": None,
        "case_type": c["case_type"],
        "category": None,
        "outcome": guess(OUTCOME_RULES, c["disposal"], "other") if c["disposal"] else None,
        "statutes": [],
        "language_original": "hi",
        "translation_method": None,
        "source_url": tar_url("data", c["year"]),
        "summary": None,
        "summary_method": None,
        "sensitive_screen": False,
        "citations": [],
        "_notes": {
            "draft": "Fill every null, confirm case_type/outcome/sensitive_screen, drop this _notes key, "
                     "then rename to metadata.json.",
            "font": "Kruti Dev (legacy font): convert to Unicode before reading" if c["script"] == "kruti_dev" else "Unicode Hindi",
            "cnr": c["cino"],
            "judge_designation": c["judge"],
            "ecourts_case_type": c["case_type_ecourts"],
            "ecourts_disposal": c["disposal"],
            "ecourts_acts": c["acts"],
            "pages": c["pages"],
            "check": c.get("check", ""),
            "source_url_note": "source_url is the public archive; the PDF inside it is " + c["member"]
                               + ". The judgment can also be looked up by CNR on services.ecourts.gov.in.",
        },
    }
    (d / "metadata.draft.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--years", default="2020-2025")
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--min-pages", type=int, default=4)
    ap.add_argument("--max-mb", type=int, default=0, help="read only the first N MB of each archive (testing)")
    ap.add_argument("--offline", action="store_true", help="skip the scan; pick from .cache/bihar")
    ap.add_argument("--seed", type=int, default=25)
    ap.add_argument("--allow-unicode", action="store_true",
                    help="also pick Unicode-font PDFs (their text layer is often broken; needs OCR)")
    args = ap.parse_args()

    a, _, b = args.years.partition("-")
    years = list(range(int(a), int(b or a) + 1))
    out = args.out
    cache = out / ".cache" / "bihar"
    cache.mkdir(parents=True, exist_ok=True)
    cand_file = cache / "candidates.json"
    max_bytes = args.max_mb * 1024 * 1024 or None

    rejected: list[dict] = []
    if args.offline:
        cands = json.loads(cand_file.read_text(encoding="utf-8"))
    else:
        cands = []
        for y in years:
            print(f"Year {y}: scanning metadata ...", file=sys.stderr)
            wanted = scan_metadata(y, max_bytes, rejected)
            print(f"Year {y}: scanning PDFs ...", file=sys.stderr)
            cands += scan_pdfs(y, wanted, max_bytes, args.min_pages, cache, rejected)
        cand_file.write_text(json.dumps(cands, indent=1, ensure_ascii=False), encoding="utf-8")
        with open(out / "rejected_bihar.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["year", "cino", "case_type", "reason"])
            w.writeheader()
            w.writerows(rejected)

    picked = pick(cands, args.count, args.seed, args.allow_unicode)
    counters: Counter = Counter()
    rows = []
    for c in sorted(picked, key=lambda c: (c["year"], c["cino"])):
        counters[c["year"]] += 1
        case_id = f"{CASE_PREFIX}-{c['year']}-{counters[c['year']]:04d}"
        write_case(c, case_id, out, cache)
        rows.append({"case_id": case_id, **{k: c[k] for k in
                     ("cino", "case_type", "case_type_ecourts", "disposal", "pages", "script", "decision_date", "acts")},
                     "check": c.get("check", "")})
    with open(out / "shortlist_bihar.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["case_id"])
        w.writeheader()
        w.writerows(rows)

    print(f"\n{len(cands)} candidates, picked {len(picked)} -> {out / 'shortlist_bihar.csv'}", file=sys.stderr)
    for label, key in [("case_type", "case_type"), ("ecourts type", "case_type_ecourts"), ("year", "year"), ("font", "script")]:
        print(f"  {label}: " + ", ".join(f"{k}={v}" for k, v in Counter(c[key] for c in picked).most_common()), file=sys.stderr)
    if not args.offline:
        print("  rejected: " + ", ".join(f"{k}={v}" for k, v in Counter(r["reason"] for r in rejected).most_common()), file=sys.stderr)
    if len(picked) < args.count:
        print(f"WARNING: only {len(picked)} of {args.count} found", file=sys.stderr)


if __name__ == "__main__":
    main()
