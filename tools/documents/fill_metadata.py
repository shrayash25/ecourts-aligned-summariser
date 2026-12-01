#!/usr/bin/env python3
"""Fill the mechanical metadata fields from cases/<id>/text.en.md.

Fills in cases/<id>/metadata.draft.json:
  citations           every case citation, statute section and article, one entry
                      per section/article per paragraph (guide section 5)
  statutes            the main sections the case is about (the most cited ones)
  outcome             only where it is null: read from the closing paragraphs
  category            from statutes and key words, using one shared list (CATEGORIES)
  neutral_citation    only where it is null: an INSC / High Court neutral citation
                      printed in paragraph 0
  translation_method  "human" for the regional cases (their English is the
                      Supreme Court's own version)

What each automatic choice was based on goes to _notes.auto, for review.
summary and summary_method are not touched, and once a summary exists the
reviewed outcome and category are kept. Run align_citations.py afterwards.

    python fill_metadata.py              # all cases with text.en.md
    python fill_metadata.py SC-2019-0002 # some
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ------------------------------------------------------------ paragraphs

def paragraphs(md: str) -> list[tuple[int, str]]:
    out, cur_n, cur = [], 0, []
    for block in re.split(r"\n\s*\n", md.strip()):
        m = re.match(r"^\[(\d+)\]\s*(.*)$", block, re.S)
        if m:
            if cur:
                out.append((cur_n, " ".join(cur)))
            cur_n, cur = int(m.group(1)), [m.group(2)]
        else:
            cur.append(block)
    if cur:
        out.append((cur_n, " ".join(cur)))
    return [(n, re.sub(r"\s+", " ", t)) for n, t in out]

# ------------------------------------------------------------ case citations

REPORTERS = (r"SCC\s*\(Cri\)|SCC\s*\(L\s*&\s*S\)|SCC\s*\(Civ\)|SCC|S\.?C\.?R\.?|SCALE|Scale|JT|E\.?L\.?T\.?|ELT|"
             r"LLJ|L\.L\.J\.|FLR|DRJ|KLT|KHC|KLJ|GLR|GLH|MLJ|M\.L\.J\.|Mad\s*LJ|Bom\s*CR|Mh\.?\s*L\.?J\.?|"
             r"Cri\.?\s*L\.?J\.?|Crl\.?\s*L\.?J\.?|ALT|ALD|AWC|RLW|RLR|WLN|DLT|Del|CTR|ITR|STC|GSTL|TMI|"
             r"STR|Taxman|taxmann\.com|ACC|ACJ|SLR|SLJ|PLR|CLJ|CWN|Cal\s*LT|KLW|BLJR|PLJR|OLR|ILR|MPLJ|JLJ|"
             r"Comp\s*Cas|CompLJ|AD|RCR|Supreme|CPJ|CPR|BC|DMC|HLR|MAC|Lab\s*IC|LLR|UPLBEC|ESC")
COURTS = (r"SC|S\.C\.|Supreme Court|SUPREME COURT|PC|P\.C\.|FC|F\.C\.|All|Bom|Cal|Del|Mad|Ker|Kar|Guj|Raj|"
          r"AP|A\.P\.|MP|M\.P\.|Ori|Orissa|Pat|P&H|P\s*&\s*H|Punj|HP|H\.P\.|J&K|Gau|Sikkim|Mys|Lah|Nag|"
          r"Bombay|Calcutta|Madras|Kerala|Allahabad|Patna|Delhi|Gujarat|Rajasthan|Karnataka|Tripura|Uttarakhand|Jhar|Chh")
CASE_PATTERNS = [
    rf"AIR\s*\d{{4}}\s*(?:{COURTS})\s*\d+",                                   # AIR 1978 SC 597
    rf"\(\d{{4}}\)\s*\d+\s*(?:{REPORTERS})\s*\d+",                            # (2014) 3 SCC 183
    rf"\[\d{{4}}\]\s*\d+\s*(?:{REPORTERS})\s*\d+",                            # [2019] 6 SCR 437
    rf"\d{{4}}\s*\(\d+\)\s*(?:{REPORTERS})\s*\d+",                            # 2019 (3) KLT 12
    rf"\(\d{{4}}\)\s*(?:{REPORTERS})\s*\d+",                                  # (2004) Cri LJ 123
    rf"\d{{4}}\s*(?:Cri\.?\s*L\.?J\.?|Crl\.?\s*L\.?J\.?|ACJ|Lab\s*IC)\s*\d+",  # 2004 Cri LJ 123
    r"\d{4}\s*SCC\s*OnLine\s*[A-Z][A-Za-z&]*\s*\d+",                         # 2021 SCC OnLine SC 45
    r"\d{4}\s*INSC\s*\d+",                                                    # 2023 INSC 512
    r"ILR\s*\(?\d{4}\)?\s*[A-Z][a-z]+\.?\s*\d+",                              # ILR 2004 Kar 123
    r"\d{4}\s*:\s*[A-Z]{2,5}(?:-[A-Z]{2,4})?\s*:\s*\d+(?:\s*-\s*DB)?",          # 2023:DHC:1234, 2023:BHC-AS:12
    r"\d{4}/[A-Z]{2,4}/\d+",                                                  # 2023/KER/12345
]
CASE_RE = re.compile("|".join(f"(?:{p})" for p in CASE_PATTERNS))

# ------------------------------------------------------------ statutes

ACT_ABBR = {
    "indian penal code": "IPC", "ipc": "IPC", "i.p.c.": "IPC", "i.p.c": "IPC",
    "code of criminal procedure": "CrPC", "criminal procedure code": "CrPC", "cr.p.c.": "CrPC", "cr.p.c": "CrPC", "crpc": "CrPC", "cr. p.c.": "CrPC", "cr.pc": "CrPC",
    "code of civil procedure": "CPC", "c.p.c.": "CPC", "cpc": "CPC", "c.p.c": "CPC",
    "indian evidence act": "Evidence Act", "evidence act": "Evidence Act",
    "negotiable instruments act": "NI Act", "n.i. act": "NI Act", "ni act": "NI Act",
    "bharatiya nyaya sanhita": "BNS", "bns": "BNS", "bharatiya nagarik suraksha sanhita": "BNSS", "bnss": "BNSS",
    "constitution": "Constitution",
}
_CAPW = r"[A-Z][A-Za-z.&'\-]*"
_CONN = r"(?:of|and|for|the|on|in|to|from|&)"
_PAREN = rf"\({_CAPW}(?:,?\s+(?:{_CAPW}|{_CONN}))*\)"
ACT_NAME = (rf"Code of Criminal Procedure(?:,?\s*\d{{4}})?|Code of Civil Procedure(?:,?\s*\d{{4}})?|IPC\b|I\.P\.C\.?|Cr\.?\s?P\.?C\.?|C\.P\.C\.?|CPC\b|N\.?I\.?\s*Act|BNSS\b|BNS\b|BSA\b|"
            rf"(?:{_CAPW}|{_PAREN})(?:,?\s+(?:{_CAPW}|{_CONN}|{_PAREN}))*?\s+(?:Act|Code|Rules|Regulations|Ordinance|Sanhita)\b"
            rf"(?:,?\s*\d{{4}})?|(?:Act|Code)\b")
SEC_LIST = r"\d+[A-Z]{0,2}(?:\s*\(\s*[0-9a-z]{1,4}\s*\))*(?:\s*(?:,|and|&|r/w|read\s+with|/|or|to|-)\s*\d+[A-Z]{0,2}(?:\s*\(\s*[0-9a-z]{1,4}\s*\))*)*"
SECTION_RE = re.compile(
    rf"\b(?:[Ss]ections?|[Ss]ecs?\.|[Ss]\.|[Ss]s\.|u/[Ss]s?\.?|[Uu]nder\s+[Ss]ection)\s*({SEC_LIST})"
    rf"(?:\s*(?:of|under)?\s*(?:the\s+)?({ACT_NAME}))?")
ARTICLE_RE = re.compile(rf"\b(?:Articles?|Arts?\.)\s*({SEC_LIST})(?:\s*(?:of)?\s*(?:the\s+)?(Constitution(?: of India)?))?")
ORDER_RE = re.compile(r"\bOrder\s+([IVXLC]+|\d+)\s*,?\s*Rules?\s*(\d+[A-Z]?(?:\s*\(\d+\))?)(?:\s*(?:of)?\s*(?:the\s+)?(CPC|C\.P\.C\.?|Code of Civil Procedure(?:,?\s*1908)?))?")
DEFINE_RE = re.compile(
    r"((?:[A-Z][A-Za-z.()&'\-]*\s+){1,10}(?:Act|Code|Rules|Sanhita)(?:,?\s*\d{4})?)\s*\(\s*(?:hereinafter|for\s+short|in\s+short)?"
    r"[^)]{0,40}?[\"“‘']([^\"”’']{2,30})[\"”’']\s*\)")


def act_short(name: str, defs: dict[str, str]) -> str | None:
    n = re.sub(r"\s+", " ", name).strip().strip(",").rstrip(".") if not re.search(r"\b[A-Z]\.[A-Z]\.$", name.strip()) else re.sub(r"\s+", " ", name).strip()
    n = re.sub(r",?\s+(\d{4})$", r", \1", n)                       # "Customs Act 1962" -> "Customs Act, 1962"
    n = re.sub(r"^(?:of|under|and|in)\s+", "", n, flags=re.I)
    n = re.sub(r"^the\s+", "", n, flags=re.I)
    low = n.lower()
    if low in defs:
        n = defs[low]
        low = n.lower()
    for k, v in ACT_ABBR.items():
        if low == k or low.startswith(k + ",") or low.startswith(k + " ") and re.match(rf"{re.escape(k)},?\s*\d{{4}}$", low):
            return v
    if re.fullmatch(r"(?:said\s+|this\s+|that\s+|principal\s+|new\s+|old\s+|amending\s+)?(?:act|code|rules)", low):
        return None  # "the Act" with no definition: unknown
    return n


def split_secs(s: str) -> list[str]:
    parts = re.split(r"\s*(?:,|\band\b|&|\br/w\b|\bread\s+with\b|/|\bor\b)\s*", s)
    out = []
    for p in parts:
        p = re.sub(r"\s+", "", p)
        r = re.match(r"^(\d+)([A-Z]{0,2})-(\d+)$", p)
        if p and re.match(r"^\d", p) and not r:
            out.append(p)
        elif r:
            out.append(p)
    return out


def statute_cites(text: str, defs: dict[str, str]) -> list[tuple[str, str]]:
    found = []
    for m in SECTION_RE.finditer(text):
        act = act_short(m.group(2), defs) if m.group(2) else None
        if not act:
            continue  # a bare "Section 34": the act is not stated
        if act == "Constitution":
            for s in split_secs(m.group(1)):
                found.append((f"Article {s}", "constitution"))
            continue
        for s in split_secs(m.group(1)):
            found.append((f"Section {s} {act}", "statute"))
    for m in ARTICLE_RE.finditer(text):
        for s in split_secs(m.group(1)):
            found.append((f"Article {s}", "constitution"))
    for m in ORDER_RE.finditer(text):
        found.append((f"Order {m.group(1)} Rule {re.sub(chr(32), '', m.group(2))} CPC", "statute"))
    return found


def definitions(text: str) -> dict[str, str]:
    """'Land Acquisition Act, 1894 (hereinafter "the Act")' -> {"the act": "Land Acquisition Act, 1894"}."""
    defs = {}
    for m in DEFINE_RE.finditer(text):
        full = re.sub(r"\s+", " ", m.group(1)).strip()
        full = re.sub(r"^(?:of|under|the|and|in)\s+", "", full, flags=re.I)
        short = m.group(2).strip().lower()
        defs[short] = full
        defs[re.sub(r"^the\s+", "", short)] = full
    return defs

# ------------------------------------------------------------ outcome

SUBJ = r"(?:appeals?|petitions?|revisions?|writ petitions?|reference|applications?|review petitions?|cases?)"
OUTCOME_RULES = [
    ("partly_allowed", r"\b(?:partly|partially|in part)\s+allowed|allowed\s+(?:in part|partly|partially)|\ballow\s+(?:the|this|these)\s+\w+\s+(?:in part|partly)"),
    ("remanded", r"\b(?:remanded|remitted)\s+(?:back\s+)?to\b|\bremit(?:ted)?\s+the\s+(?:matter|case)|\bremand(?:ed)?\b.{0,60}\bfor\s+(?:fresh|de novo|reconsideration)"),
    ("acquitted", r"\b(?:is|are|stands?)\s+acquitted\b"),
    ("convicted", r"\b(?:is|are)\s+(?:hereby\s+)?convicted\b"),
    ("allowed", rf"\b{SUBJ}\b[^.]{{0,80}}?\b(?:is|are|stands?|be|shall\s+stand|stand)\s+(?:accordingly\s+|hereby\s+|thus\s+|therefore\s+)?allowed|"
                rf"\b(?:we|I)\s+(?:accordingly\s+|therefore\s+)?allow\s+(?:the|this|these|both|all)\b|\b{SUBJ}\s+(?:succeeds?|must succeed)\b|"
                r"\ballowed\s+as\s+prayed|\brule\s+(?:is\s+)?made\s+absolute|\bresult(?:antly)?,?\s+(?:the\s+)?\w+\s+(?:is|are)\s+allowed"),
    ("dismissed", rf"\b{SUBJ}\b[^.]{{0,80}}?\b(?:is|are|stands?|be|stand)\s+(?:accordingly\s+|hereby\s+|thus\s+|therefore\s+)?dismissed|"
                  rf"\b(?:we|I)\s+(?:accordingly\s+|therefore\s+)?dismiss\s+(?:the|this|these|both|all)\b|\b{SUBJ}\s+(?:fails?|must fail)\b|"
                  r"\bdevoid of (?:any\s+)?merits?\b.{0,40}\bdismissed|\brule\s+(?:is\s+)?discharged|\bThe same (?:is|are) dismissed"),
    ("disposed", r"\b(?:is|are|stands?|stand)\s+(?:accordingly\s+)?disposed\s+of|\bdismissed\s+as\s+withdrawn|\bwithdrawn\b|\bclosed\b"),
]
# The SCR editor's result line at the very end: "Appeal allowed.", "Appeals dismissed."
EDITOR_NOTE = re.compile(r"\b(Appeals?|Petitions?|Writ Petitions?|Applications?|Review Petitions?|Transfer Petitions?|Matters?|Cases?|References?)"
                         r"\s+(partly allowed|allowed|dismissed|disposed of|disposed|remanded|withdrawn)[.\s]*$", re.I)
NOTE_MAP = {"partly allowed": "partly_allowed", "allowed": "allowed", "dismissed": "dismissed", "disposed of": "disposed",
            "disposed": "disposed", "remanded": "remanded", "withdrawn": "disposed"}


def guess_outcome(paras: list[tuple[int, str]]) -> tuple[str | None, str]:
    if paras:
        m = EDITOR_NOTE.search(paras[-1][1].strip())
        if m:
            return NOTE_MAP[m.group(2).lower()], f"editor's note: {m.group(0).strip()}"
    tail = " ".join(t for _, t in paras[-4:])
    tail = re.sub(r"(?:all\s+)?(?:the\s+)?(?:other\s+)?(?:pending|connected|miscellaneous|interlocutory)\s+(?:interlocutory\s+|civil\s+|criminal\s+)?"
                  r"(?:applications?|petitions?|IAs?|I\.As?\.?)[^.]{0,60}?(?:disposed of|closed|dismissed|stand\s+closed)",
                  " ", tail, flags=re.I)
    hits = []
    for label, pat in OUTCOME_RULES:
        for m in re.finditer(pat, tail, re.I | re.M):
            hits.append((m.start(), label, m.group(0)[:80]))
    if not hits:
        return None, "no outcome phrase in the last paragraphs"
    labels = {h[1] for h in hits}
    for strong in ("partly_allowed", "acquitted", "convicted"):
        if strong in labels:
            return strong, next(h[2] for h in hits if h[1] == strong)
    if "remanded" in labels and "dismissed" not in labels:
        return "remanded", next(h[2] for h in hits if h[1] == "remanded")
    main = [h for h in hits if h[1] in ("allowed", "dismissed")]
    if main:
        if {h[1] for h in main} == {"allowed", "dismissed"}:
            return "other", "both allowed and dismissed: " + "; ".join(h[2] for h in main[:3])
        return main[-1][1], main[-1][2]
    last = max(hits)
    return last[1], last[2]


# ------------------------------------------------------------ category

CATEGORIES = [  # (category, case_types it suits or None, pattern over statutes + text head)
    ("cheque bounce", None, r"Section 138 NI Act|dishonou?r of cheque|cheque bounce"),
    ("anticipatory bail", None, r"Section 438 CrPC|anticipatory bail|Section 482 BNSS"),
    ("bail", None, r"Section 439 CrPC|Section 437 CrPC|Section 483 BNSS|\bregular bail\b|\bgrant of bail\b|\bbail application\b"),
    ("quashing", None, r"Section 482 CrPC|Section 528 BNSS|quash(?:ing)? (?:of )?(?:the )?(?:FIR|criminal proceedings|complaint|charge ?sheet)"),
    ("maintenance", None, r"Section 125 CrPC|Section 144 BNSS|\bmaintenance\b.{0,40}\b(?:wife|child|minor)"),
    ("divorce", None, r"Section 13 Hindu Marriage Act|\bdivorce\b|dissolution of (?:the )?marriage"),
    ("child custody", None, r"\bcustody of (?:the )?(?:minor|child)|Guardians and Wards Act"),
    ("domestic violence", None, r"Protection of Women from Domestic Violence|domestic violence"),
    ("dowry", None, r"Section 498A IPC|Section 304B IPC|Dowry Prohibition"),
    ("motor accident", None, r"Motor Vehicles Act|Motor Accident|\bMACT\b"),
    ("land acquisition", None, r"Land Acquisition|Right to Fair Compensation and Transparency"),
    ("arbitration", None, r"Arbitration and Conciliation Act|\barbitral award\b|\barbitrator\b"),
    ("insolvency", None, r"Insolvency and Bankruptcy Code|\bIBC\b|corporate insolvency"),
    ("consumer dispute", None, r"Consumer Protection Act|deficiency (?:in|of) service|Consumer Disputes Redressal"),
    ("income tax", None, r"Income[- ]tax Act|Income Tax Act"),
    ("gst", None, r"Goods and Services Tax|\bGST\b|CGST"),
    ("customs and excise", None, r"Customs Act|Central Excise|Customs Tariff|Excise Act"),
    ("other tax", ("tax",), r"\btax\b|\bcess\b|\bduty\b"),
    ("murder", None, r"Section 302 IPC|Section 103 BNS|\bmurder\b"),
    ("narcotics", None, r"NDPS|Narcotic Drugs"),
    ("corruption", None, r"Prevention of Corruption Act|\bbribe\b"),
    ("cheating and fraud", None, r"Section 420 IPC|Section 406 IPC|Section 318 BNS|\bcheating\b"),
    ("sc/st atrocities", None, r"Scheduled Castes and the Scheduled Tribes \(Prevention of Atrocities\)|SC/ST Act|Atrocities Act"),
    ("disciplinary proceedings", None, r"disciplinary (?:proceedings|enquiry|inquiry|authority)|departmental (?:enquiry|inquiry|proceedings)|\bdismissal from service\b"),
    ("pension and retirement", None, r"\bpension\b|\bgratuity\b|\bretir(?:al|ement) benefits\b"),
    ("recruitment and appointment", None, r"\brecruitment\b|\bappointment\b.{0,40}\bpost\b|\bselection process\b|compassionate appointment"),
    ("promotion and seniority", None, r"\bpromotion\b|\bseniority\b"),
    ("industrial dispute", None, r"Industrial Disputes Act|\bworkman\b|\bretrenchment\b|Labour Court"),
    ("eviction", None, r"\beviction\b|Rent Control|\btenant\b.{0,40}\blandlord\b|\blandlord\b"),
    ("specific performance", None, r"specific performance|Specific Relief Act"),
    ("partition", None, r"\bpartition\b|joint (?:Hindu )?family property|coparcen"),
    ("succession and wills", None, r"\bwill\b.{0,30}\b(?:probate|testator|execution)|\bprobate\b|Succession Act|\btestat"),
    ("property", None, r"\btitle\b.{0,40}\b(?:suit|property)|\bpossession\b.{0,40}\b(?:property|land|suit)|\bsale deed\b|\bencroach"),
    ("contract", None, r"\bbreach of contract\b|Contract Act|\bagreement\b.{0,40}\bbreach\b"),
    ("company law", None, r"Companies Act|\bshareholders?\b"),
    ("intellectual property", None, r"Trade ?Marks Act|Copyright Act|Patents Act|\btrademark\b|\bpassing off\b|Designs Act"),
    ("environment", None, r"\benvironment(?:al)?\b|Forest (?:Conservation )?Act|National Green Tribunal|\bpollution\b"),
    ("elections", None, r"Representation of the People Act|\belection petition\b|\belectoral\b"),
    ("education", None, r"\badmission\b.{0,40}\b(?:course|college|university|school)|\beducational institution\b|\bNEET\b"),
    ("contempt", None, r"Contempt of Courts Act|\bcontempt\b"),
    ("fundamental rights", ("constitutional",), r"Article (?:14|19|21|32)\b"),
]
FALLBACK = {"criminal": "other criminal", "civil": "other civil", "family": "other family", "constitutional": "other constitutional",
            "labour": "other labour", "tax": "other tax", "consumer": "consumer dispute", "service": "other service", "other": "other"}


def guess_category(case_type: str, statutes: list[str], paras: list[tuple[int, str]]) -> tuple[str, str]:
    hay = " ".join(statutes) + " || " + " ".join(t for _, t in paras[:6])[:6000]
    for cat, types, pat in CATEGORIES:
        if types and case_type not in types:
            continue
        m = re.search(pat, hay, re.I)
        if m:
            return cat, m.group(0)[:60]
    return FALLBACK.get(case_type, "other"), "no key word; from case_type"

# ------------------------------------------------------------ main

def neutral_from_text(p0: str, court: str) -> str | None:
    m = re.search(r"\d{4}\s*INSC\s*\d+", p0) if court.startswith("Supreme") else \
        re.search(r"\d{4}\s*:\s*[A-Z]{2,5}(?:-[A-Z]{2,4})?\s*:\s*\d+(?:\s*-\s*DB)?|\d{4}/[A-Z]{2,4}/\d+", p0)
    return re.sub(r"\s+", " ", m.group(0)).strip() if m else None


def fill(case_dir: Path) -> dict:
    mp = case_dir / "metadata.draft.json"
    meta = json.loads(mp.read_text(encoding="utf-8"))
    md = (case_dir / "text.en.md").read_text(encoding="utf-8")
    paras = paragraphs(md)
    defs = definitions(md)
    auto = meta.setdefault("_notes", {}).setdefault("auto", {})

    cites, seen = [], set()
    for n, text in paras:
        for m in CASE_RE.finditer(text):
            c = re.sub(r"\s+", " ", m.group(0)).strip()
            if (c, n) not in seen:
                seen.add((c, n))
                cites.append({"text": c, "kind": "case_citation", "paragraph": n})
        for c, kind in statute_cites(text, defs):
            if (c, n) not in seen:
                seen.add((c, n))
                cites.append({"text": c, "kind": kind, "paragraph": n})
    own = {re.sub(r"\s+", "", x) for x in (meta.get("neutral_citation") or "", neutral_from_text(paras[0][1], meta["court"]) if paras and paras[0][0] == 0 else "") if x}
    cites = [c for c in cites if re.sub(r"\s+", "", c["text"]) not in own]  # the case's own neutral citation
    meta["citations"] = cites

    # main statutes: the most cited sections/articles (in at least 2 paragraphs, or the top one)
    counts = Counter(c["text"] for c in cites if c["kind"] in ("statute", "constitution"))
    top = [s for s, k in counts.most_common(5) if k >= 2] or [s for s, _ in counts.most_common(1)]
    meta["statutes"] = top

    if meta["outcome"] is None or (str(auto.get("outcome", "")).startswith("from text") and not reviewed):
        out, why = guess_outcome([p for p in paras if p[0] > 0])
        meta["outcome"] = out
        auto["outcome"] = f"from text: {why}"
    reviewed = bool(meta.get("summary_method"))  # outcome/category were checked when the summary was written
    if meta["category"] is None or (auto.get("category") and not reviewed):
        cat, why = guess_category(meta["case_type"], top, paras)
        meta["category"] = cat
        auto["category"] = f"{cat} <- {why}"
    if meta["neutral_citation"] is None:
        nc = neutral_from_text(paras[0][1] if paras and paras[0][0] == 0 else "", meta["court"])
        if nc:
            meta["neutral_citation"] = nc
            auto["neutral_citation"] = "from paragraph 0"
    if meta["language_original"] != "en":
        meta["translation_method"] = "human"
        auto["translation_method"] = "human: text.en.md is the Supreme Court's own English version (reference/<id>/official_en.pdf)"

    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    kinds = Counter(c["kind"] for c in cites)
    return {"case_id": case_dir.name, "case_type": meta["case_type"], "category": meta["category"],
            "outcome": meta["outcome"], "outcome_source": auto.get("outcome", "metadata (disposal field)"),
            "statutes": "; ".join(top), "case_citations": kinds["case_citation"], "statute_cites": kinds["statute"],
            "constitution_cites": kinds["constitution"], "neutral_citation": meta["neutral_citation"] or ""}


def main() -> None:
    wanted = set(sys.argv[1:])
    rows = []
    for d in sorted((ROOT / "cases").iterdir()):
        if not (d / "text.en.md").exists() or not (d / "metadata.draft.json").exists():
            continue
        if wanted and d.name not in wanted:
            continue
        rows.append(fill(d))
    with open(ROOT / "work" / "metadata_report.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} cases filled; report in work/metadata_report.csv", file=sys.stderr)


if __name__ == "__main__":
    main()
