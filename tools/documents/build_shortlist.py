#!/usr/bin/env python3
"""Pick and download a 200-case shortlist of public Indian judgments.

Sources (both CC-BY-4.0, mirrored from the official eCourts portals, no login,
no CAPTCHA):
  - s3://indian-supreme-court-judgments   (scr.sci.gov.in)
  - s3://indian-high-court-judgments      (judgments.ecourts.gov.in)

Default quotas (see docs/documents-guide.md in the RAG repo):
  70 Supreme Court, English
  70 High Court, English (spread over several High Courts)
  60 Supreme Court, regional-language version (HIN, MAR, TEL, GUJ, ...)
     The official English version is saved in reference/ for checking the
     translation. Note: these regional texts are official translations of an
     English judgment, not judgments first written in a regional language.

Output (under --out, default: the folder above this script):
  cases/<case_id>/source.pdf             the judgment as downloaded
  cases/<case_id>/metadata.draft.json    the 18 guide fields, pre-filled where
                                         the source metadata allows; the rest
                                         are null. Rename to metadata.json
                                         only after it is complete.
  reference/<case_id>/official_en.pdf    official English, regional cases only
  shortlist.csv                          one row per case picked
  rejected.csv                           candidates dropped, with the reason

Each pick is a guess: check case_type, outcome and the sensitive screen by
hand before delivery. Re-running is safe: existing PDFs are kept.

Usage:
  python3 -I build_shortlist.py                  # full run
  python3 -I build_shortlist.py --dry-run        # pick only, no PDF downloads
  python3 -I build_shortlist.py --sc-en 3 --hc-en 3 --sc-regional 3   # small test
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.fs as pafs
import pyarrow.parquet as pq

SC_BUCKET = "indian-supreme-court-judgments"
HC_BUCKET = "indian-high-court-judgments"
REGION = "ap-south-1"
USER_AGENT = "ecourts-corpus-builder/0.1 (research prototype)"

# High Court benches to draw from: (court code, bench, short code, court name).
HC_BENCHES = [
    ("7_26", "dhcdb", "DEL", "High Court of Delhi"),
    ("27_1", "newas", "BOM", "High Court of Bombay"),
    ("33_10", "hc_cis_mas", "MAD", "Madras High Court"),
    ("33_10", "mdubench", "MAD", "Madras High Court"),
    ("32_4", "highcourtofkerala", "KER", "High Court of Kerala"),
    ("24_17", "gujarathc", "GUJ", "High Court of Gujarat"),
    ("8_9", "rhcjodh240618", "RAJ", "High Court of Rajasthan"),
    ("29_3", "karnataka_bng_old", "KAR", "High Court of Karnataka"),
]

# SC language code in file names -> ISO 639-1.
SC_LANGS = {
    "HIN": "hi", "MAR": "mr", "TEL": "te", "GUJ": "gu", "MAL": "ml",
    "TAM": "ta", "BEN": "bn", "ORI": "or", "KAN": "kn", "PUN": "pa",
    "URD": "ur", "ASS": "as", "NEP": "ne", "KOK": "kok",
}
# Order of preference when spreading regional picks over languages.
REGIONAL_PRIORITY = ["HIN", "MAR", "TEL", "GUJ", "MAL", "TAM", "BEN", "ORI", "KAN", "PUN", "URD"]
MAX_PER_LANGUAGE_SHARE = 0.25

CASE_TYPES = ["criminal", "civil", "family", "constitutional", "labour", "tax", "consumer", "service", "other"]
MAX_TYPE_SHARE = 0.30

# Leave out rape, POCSO and juvenile cases entirely (guide section 6).
SENSITIVE = re.compile(
    r"\b376\s*[A-Z]{0,2}\b|\bPOCSO\b|Protection of Children from Sexual|Juvenile Justice|"
    r"child in conflict with law|\brape\b|\braped\b|prosecutrix|sexual (assault|offence|harass)|"
    r"\b354[A-D]?\b|outrag\w* (the )?modesty|\b228A\b|minor girl|victim girl|"
    r"\bBNS\b.{0,40}\b(6[3-9]|70|72)\b",
    re.IGNORECASE,
)

# First match wins; order matters (specific before general).
TYPE_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("family", re.compile(r"Hindu Marriage|divorce|matrimonial|Family Court|custody of (the )?(minor|child)|"
                          r"\bmaintenance\b.{0,40}\b(wife|125)\b|Section 125|Domestic Violence|MAT\.?\s*APP|FAMILY", re.I)),
    ("tax", re.compile(r"Income[- ]Tax|\bGST\b|Goods and Services Tax|Customs Act|Central Excise|\bVAT\b|"
                       r"Sales Tax|\bITA\b|TAX APPEAL|Service Tax|assessee", re.I)),
    ("consumer", re.compile(r"Consumer Protection|consumer (forum|commission|dispute)", re.I)),
    ("labour", re.compile(r"Industrial Disputes|workm[ae]n|Labour Court|Industrial Tribunal|gratuity|"
                          r"Employees'? (State Insurance|Compensation|Provident)|\bESIC?\b|Minimum Wages", re.I)),
    ("service", re.compile(r"\bpension\b|seniority|promotion|disciplinary (proceeding|authority|enquiry)|"
                           r"departmental (enquiry|inquiry|proceeding)|regularis|regulariz|compulsory retirement|"
                           r"dismissal from service|Service Tribunal|Administrative Tribunal|\bSERVICE\b", re.I)),
    ("criminal", re.compile(r"CRIMINAL|\bCRL\b|\bCR\.?\s?(MA|RA|A|P)\b|\bBAIL\b|Cr\.?P\.?C|\bIPC\b|Penal Code|"
                            r"NDPS|Narcotic|Negotiable Instruments|\b138\b.{0,20}N\.?I\.?|acquit|convict|"
                            r"BNSS|Bharatiya Nyaya", re.I)),
    ("constitutional", re.compile(r"Article\s+(14|19|21|25|32|226|300A)\b|WRIT PETITION.{0,20}\(CIVIL\)|"
                                  r"constitutional validity|ultra vires|fundamental right", re.I)),
    ("civil", re.compile(r"CIVIL|\bsuit\b|decree|Specific Relief|Arbitration|\bproperty\b|tenant|"
                         r"Motor Vehicles|\bMACT?\b|insurance|contract|\bRFA\b|\bFA\b|\bSA\b|\bCRP\b|"
                         r"W\.?P\.?\s*\(C\)|\bSCA\b|COMPANY|Insolvency|\bARB|O\.?M\.?P\.?|\(COMM\)|"
                         r"\bRSA\b|\bLPA\b|\bOS\b|\bAS\b|\bCS\b|\bW\.?\s?P\b|\bWA\b|\bMFA\b", re.I)),
]

SC_OUTCOMES = {
    "appeal(s) allowed": "allowed", "case allowed": "allowed", "allowed": "allowed",
    "dismissed": "dismissed", "rejected": "dismissed",
    "case partly allowed": "partly_allowed", "partly allowed": "partly_allowed",
    "disposed off": "disposed", "disposed of": "disposed", "dismissed as withdrawn": "disposed",
}

TAG_RE = re.compile(r"<[^>]+>")
JUDGMENT_HINT = re.compile(r"J\s?U\s?D\s?G\s?(E\s?)?M\s?E\s?N\s?T|reserved on|pronounced on|\bCAV\b|"
                           r"Date of (Decision|Judgment)", re.I)


def clean_html(raw: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", raw or ""))).strip()


def guess_case_type(*texts: str) -> str:
    blob = " ".join(t for t in texts if t)
    for name, pat in TYPE_RULES:
        if pat.search(blob):
            return name
    return "other"


def s3fs() -> pafs.S3FileSystem:
    return pafs.S3FileSystem(anonymous=True, region=REGION)


def s3_url(bucket: str, key: str) -> str:
    return f"https://{bucket}.s3.{REGION}.amazonaws.com/{key}"


def http_get(url: str, tries: int = 3) -> bytes | None:
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2 * (attempt + 1))
    return None


def http_json(url: str) -> dict | None:
    data = http_get(url)
    return json.loads(data) if data else None


def pdf_pages(data: bytes) -> int:
    """Rough page count without a PDF library. 0 means unknown."""
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
    if n:
        return n
    m = re.findall(rb"/Count\s+(\d+)", data)
    return max((int(x) for x in m), default=0)


# --------------------------------------------------------------------------
# Candidate loading
# --------------------------------------------------------------------------

def load_sc(fs: pafs.S3FileSystem, years: list[int]) -> list[dict]:
    rows = []
    for y in years:
        key = f"metadata/parquet/year={y}/metadata.parquet"
        try:
            t = pq.read_table(f"{SC_BUCKET}/{key}", filesystem=fs)
        except (OSError, FileNotFoundError):
            print(f"  SC {y}: no metadata, skipped", file=sys.stderr)
            continue
        en_idx = http_json(s3_url(SC_BUCKET, f"data/tar/year={y}/english/english.index.json")) or {"parts": []}
        rg_idx = http_json(s3_url(SC_BUCKET, f"data/tar/year={y}/regional/regional.index.json")) or {"parts": []}
        en_files = {f for p in en_idx["parts"] for f in p["files"]}
        rg_files = {f for p in rg_idx["parts"] for f in p["files"]}
        for r in t.to_pylist():
            path = r.get("path") or ""
            if f"{path}_EN.pdf" not in en_files:
                continue
            raw = r.get("raw_html") or ""
            text = clean_html(raw)
            m = re.search(r"Case No\s*:\s*(.+?)\s*\|", text)
            case_no = m.group(1).strip() if m else ""
            m = re.search(r"Coram\s*:\s*(.*?)</strong>", raw, re.S)
            coram = clean_html(re.sub(r"<sup.*?</sup>", "", m.group(1), flags=re.S)) if m else ""
            bench = [b.strip(" *") for b in coram.split(",")]
            m = re.search(r"Coram\s*:.*?</strong>(.*?)Decision Date", raw, re.S)
            head = clean_html(m.group(1)) if m else ""
            regional = [code for code in REGIONAL_PRIORITY if f"{path}_{code}.pdf" in rg_files]
            dd = r.get("decision_date") or ""  # DD-MM-YYYY
            iso = f"{dd[6:10]}-{dd[3:5]}-{dd[0:2]}" if re.fullmatch(r"\d\d-\d\d-\d{4}", dd) else None
            rows.append({
                "src": "SC", "year": y, "path": path,
                "title": (r.get("title") or "").replace(" versus ", " v. ").strip(),
                "court": "Supreme Court of India", "bench": [b for b in bench if b],
                "decision_date": iso, "case_number": case_no,
                "neutral_citation": r.get("case_id") or None,
                "outcome_raw": (r.get("disposal_nature") or "").strip(),
                "regional": regional, "screen_text": f"{r.get('title')} {case_no} {head}",
                "type_text": f"{case_no} {head}",
                "en_url": s3_url(SC_BUCKET, f"data/pdf/year={y}/english/{path}_EN.pdf"),
            })
        print(f"  SC {y}: {len(rows)} candidates so far", file=sys.stderr)
    return rows


def load_hc(fs: pafs.S3FileSystem, year: int) -> list[dict]:
    rows = []
    cols = ["title", "description", "judge", "pdf_link", "cnr", "decision_date", "disposal_nature"]
    for court, bench, short, name in HC_BENCHES:
        key = f"metadata/parquet/year={year}/court={court}/bench={bench}/metadata.parquet"
        try:
            t = pq.read_table(f"{HC_BUCKET}/{key}", filesystem=fs, columns=cols)
        except (OSError, FileNotFoundError):
            print(f"  HC {short} {year}: no metadata, skipped", file=sys.stderr)
            continue
        n0 = len(rows)
        for r in t.to_pylist():
            desc = r.get("description") or ""
            link = r.get("pdf_link") or ""
            # description is only the first ~300 characters of page 1. Skip unreadable
            # ones; rank likely full judgments first. Short daily orders are dropped
            # later by the page-count check.
            if not link or len(desc) < 80 or sum(c.isascii() for c in desc) < 0.95 * len(desc):
                continue
            pref = bool(JUDGMENT_HINT.search(desc))
            title = r.get("title") or ""
            m = re.match(r"(.+?) of (.+)$", title)
            case_no, parties = (m.group(1), m.group(2)) if m else ("", title)
            dd = r.get("decision_date")
            rows.append({
                "src": "HC", "year": year, "hc": short, "path": link,
                "title": re.sub(r"\s+", " ", parties.replace(" Vs ", " v. ")).strip(),
                "court": name,
                "bench": [re.sub(r"HON'?BLE (MR\.?|MRS\.?|MS\.?|DR\.?)?\s*(JUSTICE)?\s*", "", j).strip()
                          for j in (r.get("judge") or "").split(",") if j.strip()],
                "decision_date": dd.strftime("%Y-%m-%d") if dd is not None else None,
                "case_number": case_no, "neutral_citation": None,
                "outcome_raw": (r.get("disposal_nature") or "").strip(),
                "regional": [], "screen_text": f"{title} {desc}", "type_text": f"{case_no} {desc}", "pref": pref,
                "en_url": s3_url(HC_BUCKET, f"data/pdf/year={year}/court={court}/bench={bench}/{link.rsplit('/', 1)[-1]}"),
            })
        print(f"  HC {short} {year}: {len(rows) - n0} candidates", file=sys.stderr)
    return rows


# --------------------------------------------------------------------------
# Selection
# --------------------------------------------------------------------------

def balanced_order(cands: list[dict], key: str, rng: random.Random) -> list[dict]:
    """Interleave candidates round-robin across groups of `key`, shuffled within groups."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in cands:
        groups[c[key]].append(c)
    for g in groups.values():
        rng.shuffle(g)
    order = sorted(groups, key=lambda k: (k == "other", k))
    out = []
    while any(groups.values()):
        for k in order:
            if groups[k]:
                out.append(groups[k].pop())
    return out


def fill(quota: int, cands: list[dict], used: set[str], args, out_dir: Path, ids: Counter,
         picked: list[dict], rejected: list[dict], bucket: str, lang_key: str | None = None) -> None:
    type_cap = max(1, int(quota * MAX_TYPE_SHARE))
    lang_cap = max(1, int(quota * MAX_PER_LANGUAGE_SHARE))
    types: Counter = Counter()
    langs: Counter = Counter()
    got = 0
    for c in cands:
        if got >= quota:
            break
        uid = f"{c['src']}:{c['path']}"
        # Same parties = same dispute (High Courts publish several orders per case).
        pkey = "parties:" + re.sub(r"[^a-z]", "", c["title"].lower())[:50]
        if uid in used or pkey in used:
            continue
        if types[c["case_type"]] >= type_cap:
            continue
        lang = None
        if lang_key:
            lang = next((code for code in REGIONAL_PRIORITY if code in c["regional"] and langs[code] < lang_cap), None)
            if lang is None:
                continue
        # Allocate an ID: SC-2023-0001 / HC-DEL-2023-0001.
        prefix = f"SC-{c['year']}" if c["src"] == "SC" else f"HC-{c['hc']}-{c['year']}"
        ids[prefix] += 1
        case_id = f"{prefix}-{ids[prefix]:04d}"
        pdf_url = c["en_url"] if not lang else c["en_url"].replace("/english/", "/regional/").replace("_EN.pdf", f"_{lang}.pdf")
        ok, why = True, ""
        if not args.dry_run:
            ok, why = download_case(case_id, c, pdf_url, lang, out_dir, args.min_pages)
            time.sleep(args.delay)
        if not ok:
            ids[prefix] -= 1
            rejected.append({"bucket": bucket, "title": c["title"], "url": pdf_url, "reason": why})
            used.add(uid)
            continue
        used.update((uid, pkey))
        types[c["case_type"]] += 1
        if lang:
            langs[lang] += 1
        got += 1
        picked.append(build_meta(case_id, c, pdf_url, lang) | {"_bucket": bucket})
        print(f"  [{bucket} {got}/{quota}] {case_id} {c['case_type']:<14} {lang or 'EN'}  {c['title'][:60]}", file=sys.stderr)
    if got < quota:
        print(f"WARNING: {bucket} filled {got}/{quota}; widen --sc-years / --hc-year", file=sys.stderr)


def download_case(case_id: str, c: dict, pdf_url: str, lang: str | None, out_dir: Path, min_pages: int) -> tuple[bool, str]:
    case_dir = out_dir / "cases" / case_id
    target = case_dir / "source.pdf"
    if target.exists() and target.read_bytes()[:5] == b"%PDF-":
        return True, ""
    data = http_get(pdf_url)
    if not data:
        return False, "download failed"
    if data[:5] != b"%PDF-":
        return False, "not a PDF"
    pages = pdf_pages(data)
    if 0 < pages < min_pages:
        return False, f"only {pages} pages"
    case_dir.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if lang:
        ref = http_get(c["en_url"])
        if ref and ref[:5] == b"%PDF-":
            ref_dir = out_dir / "reference" / case_id
            ref_dir.mkdir(parents=True, exist_ok=True)
            (ref_dir / "official_en.pdf").write_bytes(ref)
    return True, ""


def build_meta(case_id: str, c: dict, pdf_url: str, lang: str | None) -> dict:
    outcome = SC_OUTCOMES.get(c["outcome_raw"].lower()) if c["src"] == "SC" else None
    return {
        "case_id": case_id,
        "title": c["title"],
        "court": c["court"],
        "bench": c["bench"],
        "decision_date": c["decision_date"],
        "case_number": c["case_number"],
        "neutral_citation": c["neutral_citation"],
        "case_type": c["case_type"],
        "category": None,
        "outcome": outcome,
        "statutes": [],
        "language_original": SC_LANGS[lang] if lang else "en",
        "translation_method": None,  # set when the English translation is made
        "source_url": pdf_url,
        "summary": None,
        "summary_method": None,
        "sensitive_screen": False,
        "citations": [],
        "_outcome_raw": c["outcome_raw"],
        "_official_en_url": c["en_url"] if lang else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--sc-en", type=int, default=70)
    ap.add_argument("--hc-en", type=int, default=70)
    ap.add_argument("--sc-regional", type=int, default=60)
    ap.add_argument("--sc-years", default="2019-2024", help="range like 2019-2024")
    ap.add_argument("--hc-year", type=int, default=2023)
    ap.add_argument("--min-pages", type=int, default=4, help="skip PDFs shorter than this")
    ap.add_argument("--delay", type=float, default=0.5, help="seconds between downloads")
    ap.add_argument("--seed", type=int, default=25)
    ap.add_argument("--dry-run", action="store_true", help="pick only, download nothing")
    args = ap.parse_args()

    a, _, b = args.sc_years.partition("-")
    sc_years = list(range(int(a), int(b or a) + 1))
    rng = random.Random(args.seed)
    fs = s3fs()

    print("Loading Supreme Court metadata ...", file=sys.stderr)
    sc = load_sc(fs, sc_years)
    print("Loading High Court metadata ...", file=sys.stderr)
    hc = load_hc(fs, args.hc_year)

    rejected: list[dict] = []
    kept_sc, kept_hc = [], []
    for c in sc + hc:
        if SENSITIVE.search(c["screen_text"]):
            rejected.append({"bucket": c["src"], "title": c["title"], "url": c["en_url"], "reason": "sensitive screen"})
            continue
        c["case_type"] = guess_case_type(c["type_text"])
        (kept_sc if c["src"] == "SC" else kept_hc).append(c)

    # High Courts: interleave courts and case types; likely full judgments first.
    sc_order = balanced_order(kept_sc, "case_type", rng)
    hc_by_court: dict[str, list[dict]] = defaultdict(list)
    for c in balanced_order(kept_hc, "case_type", rng):
        hc_by_court[c["hc"]].append(c)
    for lst in hc_by_court.values():
        lst.sort(key=lambda c: not c["pref"])  # stable: keeps the type interleaving
    hc_order = []
    while any(hc_by_court.values()):
        for k in sorted(hc_by_court):
            if hc_by_court[k]:
                hc_order.append(hc_by_court[k].pop(0))
    sc_reg_order = [c for c in sc_order if c["regional"]]

    out = args.out
    picked: list[dict] = []
    used: set[str] = set()
    ids: Counter = Counter()
    # Regional first: they need a case that has a regional version.
    print(f"Picking {args.sc_regional} SC regional ...", file=sys.stderr)
    fill(args.sc_regional, sc_reg_order, used, args, out, ids, picked, rejected, "sc_regional", lang_key="regional")
    print(f"Picking {args.sc_en} SC English ...", file=sys.stderr)
    fill(args.sc_en, sc_order, used, args, out, ids, picked, rejected, "sc_en")
    print(f"Picking {args.hc_en} HC English ...", file=sys.stderr)
    fill(args.hc_en, hc_order, used, args, out, ids, picked, rejected, "hc_en")

    out.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        for m in picked:
            d = out / "cases" / m["case_id"]
            meta = {k: v for k, v in m.items() if not k.startswith("_")}
            meta["_notes"] = {
                "draft": "Fill every null, confirm case_type/outcome/sensitive_screen, drop this _notes key, "
                         "then rename to metadata.json.",
                "outcome_raw": m["_outcome_raw"],
                "official_en_url": m["_official_en_url"],
            }
            (d / "metadata.draft.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    fields = ["case_id", "_bucket", "court", "decision_date", "case_number", "case_type", "outcome",
              "_outcome_raw", "language_original", "title", "source_url", "_official_en_url"]
    with open(out / "shortlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(picked)
    with open(out / "rejected.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["bucket", "reason", "title", "url"])
        w.writeheader()
        w.writerows(rejected)

    total = len(picked)
    print(f"\nPicked {total} cases -> {out / 'shortlist.csv'}", file=sys.stderr)
    for label, cnt in [("bucket", Counter(m["_bucket"] for m in picked)),
                       ("case_type", Counter(m["case_type"] for m in picked)),
                       ("language", Counter(m["language_original"] for m in picked)),
                       ("court", Counter(m["court"] for m in picked))]:
        print(f"  {label}: " + ", ".join(f"{k}={v}" for k, v in cnt.most_common()), file=sys.stderr)
    print(f"  rejected: " + ", ".join(f"{k}={v}" for k, v in Counter(r['reason'] for r in rejected).most_common()), file=sys.stderr)


if __name__ == "__main__":
    main()
