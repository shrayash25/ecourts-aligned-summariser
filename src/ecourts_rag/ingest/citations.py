"""Legal reference extraction (R4) and the translation preservation check (R38).

Each reference has:
  kind        air | scc | scc_online | scr | neutral | section | article | case_name
  raw         the matched text
  normalised  canonical form, e.g. "section 302 ipc", "air 1978 sc 597"
  key         form used to compare an original paragraph with its translation. For sections
              and articles the act name is dropped, because translated act names vary.

Regional-language words for "section" and "article" are listed in REGIONAL_SECTION_WORDS and
REGIONAL_ARTICLE_WORDS. Extend these when the real corpus shows other forms.
"""

import re
import unicodedata
from dataclasses import dataclass

# --- helpers -------------------------------------------------------------------------------


def ascii_digits(text: str) -> str:
    """Turn any Unicode decimal digit (e.g. Devanagari ३०२) into ASCII (302)."""
    out: list[str] = []
    for ch in text:
        if ch.isdigit() and not ch.isascii():
            try:
                out.append(str(unicodedata.digit(ch)))
                continue
            except ValueError:
                pass
        out.append(ch)
    return "".join(out)


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace(".", "")).strip().lower()


@dataclass(frozen=True)
class LegalReference:
    kind: str
    raw: str
    normalised: str
    key: str


# --- reporter citations --------------------------------------------------------------------

_AIR = re.compile(r"\bA\.?\s?I\.?\s?R\.?\s*(\d{4})\s+([A-Z][A-Za-z]{1,12})\s+(\d{1,5})\b")
_SCC_ONLINE = re.compile(r"\b(\d{4})\s+S\.?C\.?C\.?\s+On[Ll]ine\s+([A-Za-z]{2,10})\s+(\d{1,6})\b")
_SCC = re.compile(r"\(?\b(\d{4})\)?\s+(\d{1,2})\s+S\.?C\.?C\.?\s+(\d{1,5})\b")
_SCR = re.compile(r"\[?\b(\d{4})\]?\s+(\d{1,2})\s+S\.?C\.?R\.?\s+(\d{1,5})\b")
_NEUTRAL_COLON = re.compile(r"\b(\d{4})\s*:\s*([A-Z]{2,8})\s*:\s*(\d{1,6})\b")
_NEUTRAL_INSC = re.compile(r"\b(\d{4})\s+INSC\s+(\d{1,6})\b")

# --- sections and articles -----------------------------------------------------------------

_NUM = r"\d{1,4}[A-Z]{0,2}(?:\s*\(\s*[0-9A-Za-z]{1,4}\s*\))*"
_NUM_LIST = rf"{_NUM}(?:\s*(?:,|and|&|/|or)\s*{_NUM})*"

ACTS: dict[str, str] = {
    r"I\.?\s?P\.?\s?C\.?|Indian Penal Code": "ipc",
    r"Cr\.?\s?P\.?\s?C\.?|Code of Criminal Procedure": "crpc",
    r"C\.?\s?P\.?\s?C\.?|Code of Civil Procedure": "cpc",
    r"BNSS|Bharatiya Nagarik Suraksha Sanhita": "bnss",
    r"BNS|Bharatiya Nyaya Sanhita": "bns",
    r"BSA|Bharatiya Sakshya Adhiniyam": "bsa",
    r"Evidence Act": "evidence act",
    r"NDPS Act|Narcotic Drugs and Psychotropic Substances Act": "ndps act",
    r"N\.?\s?I\.?\s?Act|Negotiable Instruments Act": "ni act",
    r"POCSO Act|Protection of Children from Sexual Offences Act": "pocso act",
    r"Consumer Protection Act(?:,?\s*\d{4})?": "consumer protection act",
    r"Transfer of Property Act": "transfer of property act",
    r"Hindu Marriage Act": "hindu marriage act",
}
_ACT_ALT = "|".join(f"(?:{p})" for p in ACTS)

_SECTION_EN = re.compile(
    rf"\b(?:[Ss]ections?|[Ss]ecs?\.|[Ss]\.|[Uu]/[Ss]\.?)\s*({_NUM_LIST})"
    rf"(?:\s+(?:of\s+(?:the\s+)?)?({_ACT_ALT}))?"
)
_ARTICLE_EN = re.compile(rf"\b[Aa]rt(?:icles?|s?\.)\s*({_NUM_LIST})")

REGIONAL_SECTION_WORDS = [
    "धारा",  # Hindi
    "धाराओं",  # Hindi plural
    "कलम",  # Marathi
    "કલમ",  # Gujarati
    "ধারা",  # Bengali
    "ধাৰা",  # Assamese
    "ਧਾਰਾ",  # Punjabi
    "ଧାରା",  # Odia
    "பிரிவு",  # Tamil
    "సెక్షన్",  # Telugu
    "ಸೆಕ್ಷನ್",  # Kannada
    "ಕಲಂ",  # Kannada
    "വകുപ്പ്",  # Malayalam
    "دفعہ",  # Urdu
]
REGIONAL_ARTICLE_WORDS = ["अनुच्छेद", "অনুচ্ছেদ", "ਅਨੁਛੇਦ", "અનુચ્છેદ", "ଅନୁଚ୍ଛେଦ"]

_SECTION_REGIONAL = re.compile(
    rf"(?:{'|'.join(map(re.escape, REGIONAL_SECTION_WORDS))})\s*({_NUM_LIST})"
)
_ARTICLE_REGIONAL = re.compile(
    rf"(?:{'|'.join(map(re.escape, REGIONAL_ARTICLE_WORDS))})\s*({_NUM_LIST})"
)

# --- case names ----------------------------------------------------------------------------

_WORD = r"[A-Z][A-Za-z.&'\u2019-]*"  # \u2019 = typographic apostrophe
_CASE_NAME = re.compile(
    rf"\b({_WORD}(?:\s+(?:{_WORD}|of|and|&)){{0,6}})\s+v(?:s)?\.?\s+"
    rf"({_WORD}(?:\s+(?:{_WORD}|of|and|&)){{0,6}})"
)


def _split_numbers(num_list: str) -> list[str]:
    nums = re.findall(_NUM, num_list)
    return [re.sub(r"\s+", "", n).lower() for n in nums]


def _act_code(act_raw: str | None) -> str | None:
    if not act_raw:
        return None
    for pattern, code in ACTS.items():
        if re.fullmatch(pattern, act_raw.strip(), flags=re.IGNORECASE):
            return code
    return _squash(act_raw)


_LEADING_WORDS = re.compile(
    r"^(?:(?:In|See|Also|Cf|Thus|Hence|Further|Moreover|Relying|Following|Applying|"
    r"The|This|That|Court|Judgment|Case|Decision|Held|Per|Vide)\.?\s+)+"
)


def _strip_trailing_connectors(name: str) -> str:
    return re.sub(r"(?:\s+(?:of|and|&))+$", "", name).strip()


def _strip_leading_words(name: str) -> str:
    return _LEADING_WORDS.sub("", name).strip()


def extract_references(text: str, *, regional: bool = False) -> list[LegalReference]:
    """All legal references in one paragraph, de-duplicated by (kind, normalised)."""
    text = ascii_digits(text)
    found: list[LegalReference] = []

    def add(kind: str, raw: str, normalised: str, key: str | None = None) -> None:
        found.append(LegalReference(kind, raw.strip(), normalised, key or normalised))

    for m in _AIR.finditer(text):
        add("air", m.group(0), f"air {m[1]} {m[2].lower()} {m[3]}")
    for m in _SCC_ONLINE.finditer(text):
        add("scc_online", m.group(0), f"scc online {m[1]} {m[2].lower()} {m[3]}")
    for m in _SCC.finditer(text):
        add("scc", m.group(0), f"scc {m[1]} {m[2]} {m[3]}")
    for m in _SCR.finditer(text):
        add("scr", m.group(0), f"scr {m[1]} {m[2]} {m[3]}")
    for m in _NEUTRAL_COLON.finditer(text):
        add("neutral", m.group(0), f"neutral {m[1]} {m[2].lower()} {m[3]}")
    for m in _NEUTRAL_INSC.finditer(text):
        add("neutral", m.group(0), f"neutral {m[1]} insc {m[2]}")

    for m in _SECTION_EN.finditer(text):
        act = _act_code(m.group(2))
        for num in _split_numbers(m.group(1)):
            norm = f"section {num}" + (f" {act}" if act else "")
            add("section", m.group(0), norm, key=f"section {num}")
    for m in _ARTICLE_EN.finditer(text):
        for num in _split_numbers(m.group(1)):
            add("article", m.group(0), f"article {num}")

    if regional:
        for m in _SECTION_REGIONAL.finditer(text):
            for num in _split_numbers(m.group(1)):
                add("section", m.group(0), f"section {num}")
        for m in _ARTICLE_REGIONAL.finditer(text):
            for num in _split_numbers(m.group(1)):
                add("article", m.group(0), f"article {num}")

    for m in _CASE_NAME.finditer(text):
        left = _strip_leading_words(_strip_trailing_connectors(m.group(1)))
        right = _strip_trailing_connectors(m.group(2))
        if left and right:
            add("case_name", m.group(0), f"{_squash(left)} v {_squash(right)}")

    seen: set[tuple[str, str]] = set()
    unique: list[LegalReference] = []
    for ref in found:
        if (ref.kind, ref.normalised) not in seen:
            seen.add((ref.kind, ref.normalised))
            unique.append(ref)
    return unique


# Kinds compared between an original paragraph and its English translation (R38).
# Case names are left out: transliteration of party names is not stable.
PRESERVED_KINDS = frozenset({"air", "scc", "scc_online", "scr", "neutral", "section", "article"})


def missing_in_translation(original: str, english: str) -> list[LegalReference]:
    """References found in the original paragraph whose key is absent from the English one."""
    en_keys = {r.key for r in extract_references(english)}
    return [
        r
        for r in extract_references(original, regional=True)
        if r.kind in PRESERVED_KINDS and r.key not in en_keys
    ]
