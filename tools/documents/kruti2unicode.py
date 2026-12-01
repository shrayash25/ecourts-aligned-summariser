#!/usr/bin/env python3
"""Convert Kruti Dev 010 text (as extracted from a PDF) to Unicode Hindi.

Kruti Dev is a legacy font: Hindi was typed with Latin keys, so a PDF's text
layer holds strings like "U;k;ky;" for "न्यायालय". This module maps those keys
back to Unicode and fixes two ordering differences:
  - the short-i sign (ि, key "f") is typed before its consonant;
  - the reph (र्, key "Z") is typed after its consonant and vowel signs.

Text that is already English (case numbers, "S.T. Case No. 195") is left
alone: a line is converted only if it looks like Kruti Dev (see is_kruti_line).

Usage as a script (PDF input needs: pip install pypdf):
  python3 -I kruti2unicode.py in.txt > out.txt
  python3 -I kruti2unicode.py --pdf source.pdf > out.txt
  python3 -I kruti2unicode.py --cases ..      # every Kruti Dev case in ../cases
                                              # -> ../work/<case_id>/original.hi.txt
"""

from __future__ import annotations

import re
import sys
import unicodedata

# Longest keys are matched first, so the order here does not matter.
MAP: dict[str, str] = {
    # Independent vowels
    "v‚": "ऑ", "vks": "ओ", "vkS": "औ", "vk": "आ", "v": "अ",
    "bZ": "ई", "b": "इ", "m": "उ", "Å": "ऊ", ",s": "ऐ", ",": "ए", "_": "ऋ",
    # Consonants (full) and half forms. "Xk" style half+ा is handled by a rule.
    "d": "क", "D": "क्", "[": "ख्", "x": "ग", "X": "ग्", "?": "घ्", "³": "ङ",
    "p": "च", "P": "च्", "N": "छ", "t": "ज", "T": "ज्", ">": "झ", "÷": "झ्", "¥": "ञ",
    "V": "ट", "B": "ठ", "M": "ड", "<": "ढ", ".": "ण्",
    "r": "त", "R": "त्", "F": "थ्", "n": "द", "/": "ध्", "è": "ध्", "Ë": "ध्",
    "u": "न", "U": "न्", "i": "प", "I": "प्", "Q": "फ", "¶": "फ्",
    "c": "ब", "C": "ब्", "H": "भ्", "e": "म", "E": "म्",
    ";": "य", "¸": "य्", "j": "र", "y": "ल", "Y": "ल्", "G": "ळ", "o": "व", "O": "व्",
    "'": "श्", "’": "श्", "\"": "ष्", "”": "ष्", "“": "ष्", "l": "स", "L": "स्", "g": "ह",
    # Conjuncts with their own keys
    "{": "क्ष्", "K": "ज्ञ", "J": "श्र", "=": "त्र", "«": "त्र्", "}": "द्व", "|": "द्य",
    ")": "द्ध", "Ùk": "त्त", "Ù": "त्त्", "Dr": "क्त", "–": "दृ", "—": "कृ", "Ñ": "कृ",
    "é": "न्न", "™": "न्न्", "à": "ह्न", "á": "ह्य", "â": "हृ", "ã": "ह्म", "º": "ह्",
    "í": "द्द", "Ì": "द्द", "Í": "ट्ट", "Î": "ट्ठ", "Ï": "ड्ड", "ê": "ट्ट", "ë": "ट्ठ",
    "ì": "ड्ड", "ï": "ड्ढ", "ô": "क्क", "Ø": "क्र", "Ý": "फ्र", "æ": "द्र", "ç": "प्र",
    "Á": "प्र", "#": "रू", ":": "रु",
    # Vowel signs and marks
    # "kW" (ा + candra) is ॉ in loanwords (डॉक्टर) but ाँ in some Hindi words
    # (जाँच); NATIVE_AA_CANDRA below fixes the common ones. "W" elsewhere is ँ.
    "vkW": "ऑ", "kW": "ॉ", "k‚": "ॉ", "‚": "ॉ", "W": "ँ", "ks": "ो", "kS": "ौ", "k": "ा", "h": "ी", "q": "ु", "w": "ू",
    "`": "ृ", "s": "े", "S": "ै", "a": "ं", "¡": "ँ", "f": "ि", "z": "्र", "ª": "्र",
    "~j": "्र", "~": "्", "î": "्य", "+": "़", "Z": "",  # reph placeholder
    # Punctuation
    "A": "।", "]": ",", "%": ":", "&": "-", "\xad": "-", "-": ".", "@": "/", "\\": "?",
    "¼": "(", "½": ")", "¿": "{", "À": "}", "(": ";", "^": "‘", "*": "’",
    "Œ": "॰", "ñ": "॰",
}
# Hindi words typed with "kW" that need ाँ, not ॉ (matched as word starts).
NATIVE_AA_CANDRA = ["जॉच", "पॉच", "गॉव", "मॉग", "सॉप", "सॉस", "बॉध", "दॉत", "चॉद", "झॉक",
                    "कॉट", "कॉच", "भॉति", "तॉब", "वहॉ", "यहॉ", "जहॉ", "कहॉ", "मियॉ", "आसमॉ", "बॉह", "खॉ"]
_NATIVE = re.compile("(?<![ऀ-ॿ])(" + "|".join(NATIVE_AA_CANDRA) + ")")
_NATIVE_SHORT = re.compile("(?<![ऀ-ॿ])(मॉ|हॉ)(?![ऀ-ॿ])")  # माँ, हाँ
# English fragments that appear inside Kruti lines and must not be converted.
# Section references typed with English brackets/slashes ("3(2)(va)", "498(A)",
# "302/34"), vehicle numbers ("WB-51C-0621") and roman list numbers ("II.").
_KEEP = re.compile(
    r"Sd/-|Page\s+\d+\s+of\s+\d+|\b[A-Z]{2}[ -]?\d{1,2}[ -]?[A-Z]{1,3}[ -.]?\d{2,4}\b|"
    r"\d+[A-Za-z]?(?:\([0-9A-Za-z-]{1,6}\))+|\d+(?:/\d+)+|(?<![A-Za-z])[IVX]{1,4}\.(?=\s)"
)
_FOOTER = re.compile(r"\s*Page\s+\d+\s+of\s+\d+\s*")

_KEYS = sorted(MAP, key=len, reverse=True)
_TOKEN = re.compile("|".join(re.escape(k) for k in _KEYS))
_CURRENT: dict[str, str] = MAP   # MAP with this document's curly-quote reading (see convert)

# Word processors turn the typed ' (श) and " (ष) keys into curly quotes, and
# which curly quote ends up meaning which letter varies by document. convert()
# tries both readings and keeps the one that yields more of these common words.
_SHA_WORDS = {"आदेश", "विश्वास", "शाम", "निर्देश", "प्रवेश", "देश", "शिकायत", "शरीर", "शव", "शामिल",
              "शपथ", "शराब", "दर्शाया", "प्रत्यक्षदर्शी", "पेश", "कोशिश", "शुरू", "शहर", "शादी", "निशान",
              "बेहोश", "आशय", "पश्चात्", "न्यायाधीश", "शिकायतकर्ता", "वादिनी", "शक", "शंका", "उद्देश्य", "आवश्यक"}
_SSA_WORDS = {"वर्ष", "विशेष", "निष्कर्ष", "पोषणीय", "दृष्टया", "षड्यंत्र", "पुरुष", "विष्णु", "भाषा", "विषय",
              "संतोष", "दोष", "दोषी", "निर्दोष", "मनुष्य", "स्पष्ट", "कष्ट", "नष्ट", "भविष्य", "शेष", "अवशेष",
              "पक्ष", "विश्लेषण", "उत्कृष्ट", "आकर्षित", "प्रदर्शित"}

C = "[क-हक़-य़]़?"              # consonant (+ nukta)
CLUSTER = f"(?:{C}्)*{C}"                          # e.g. स्थ, प्र
MATRAS = "[ा-ौँ-ःॅ]*"          # vowel signs, anusvara, candrabindu
_I_SIGN = re.compile(f"ि({CLUSTER})")
_REPH = re.compile(f"({CLUSTER})({MATRAS})")

# Words that only occur in Kruti Dev output (and never in English text).
_KRUTI_HINT = re.compile(r"(?<![A-Za-z])(ds|dk|dh|esa|gS|vkSj|fd|ls|us|;g|dks|rFkk|/kkjk|U;k;ky;|vfHk;qDr|lk{kh|xokg|Fkkuk|ftyk)(?![A-Za-z])")
# Longer English words only: short ones ("is", "us", "og") are also Kruti words.
_ENGLISH = re.compile(r"\b(the|and|was|with|that|this|which|for|case|court|state|accused|witness|stated)\b", re.I)


def is_kruti_line(line: str) -> bool:
    """Guess whether a line is Kruti Dev rather than English."""
    words = re.findall(r"[A-Za-z;'\"/\[\]{}]+", line)
    if not words:
        return False
    eng = len(_ENGLISH.findall(line))
    hint = len(_KRUTI_HINT.findall(line))
    if hint > eng:
        return True
    if eng:
        return False
    # No clear signal: Kruti words are full of ; k h s and rarely look like English.
    odd = sum(1 for w in words if re.search(r"[;/\[\]{}]|[a-z][A-Z]|^[A-Z]{1,2}[a-z]|k[a-z]*k", w))
    return odd >= max(1, len(words) // 3)


def convert_kruti(text: str) -> str:
    """Convert a Kruti Dev string to Unicode (no English detection)."""
    text = text.replace("\xa0", " ")
    parts = _KEEP.split(text)
    kept = _KEEP.findall(text)
    out = [_convert_part(p) for p in parts]
    return "".join(x for pair in zip(out, kept + [""]) for x in pair)


def _convert_part(text: str) -> str:
    s = _TOKEN.sub(lambda m: _CURRENT[m.group(0)], text)
    s = s.replace("\u094d\u093e", "")          # half form + ा stem = full consonant (Lk -> स)
    s = s.replace("\u094d\u094b", "\u0947")    # half form + ks = full + े  ('ks -> शे)
    s = s.replace("\u094d\u094c", "\u0948")    # half form + kS = full + ै  ('kS -> शै)
    s = s.replace("\u094d\u0949", "\u0949")    # half form + kW = full + ॉ
    s = s.replace("अा", "आ").replace("अो", "ओ").replace("अौ", "औ")
    s = _I_SIGN.sub(lambda m: m.group(1) + "\u093f", s)
    for _ in range(3):                         # nested cases are rare; a few passes is plenty
        s2 = _REPH.sub(lambda m: "र्" + m.group(1) + m.group(2), s)
        if s2 == s:
            break
        s = s2
    s = s.replace("\ue000", "र्")              # a reph with nothing before it
    s = re.sub("\u0902([\u093e-\u094c])", "\\1\u0902", s)  # anusvara typed before a vowel sign (मंे -> में)
    # Vowel signs typed in two strokes or twice (केाई -> कोई, केे -> के).
    for a, b in (("\u0947\u093e", "\u094b"), ("\u093e\u0947", "\u094b"), ("\u093e\u0948", "\u094c"),
                 ("\u0948\u093e", "\u094c"), ("\u0947\u0947", "\u0947"), ("\u094b\u0947", "\u094b")):
        s = s.replace(a, b)
    s = _NATIVE.sub(lambda m: m.group(1).replace("ॉ", "ाँ"), s)
    s = _NATIVE_SHORT.sub(lambda m: m.group(1).replace("ॉ", "ाँ"), s)
    s = s.replace("\u0902\u0902", "\u0902")
    # The PDF text layer sometimes puts a space between a sign and its letter.
    s = re.sub(f"(?<![\u0900-\u097f])\u093f\\s+({CLUSTER})", lambda m: m.group(1) + "\u093f", s)
    s = re.sub("([\u0900-\u097f])\\s+([\u0901\u0902])(?![\u0900-\u097f])", r"\1\2", s)
    return unicodedata.normalize("NFC", s)


def _load_words() -> set[str]:
    for path in ("/usr/share/dict/words", "/usr/dict/words"):
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                return {w.strip().lower() for w in f if len(w.strip()) >= 3}
        except OSError:
            continue
    return set()


_WORDS = _load_words()
_SHORT_EN = {"a", "an", "to", "of", "in", "on", "by", "is", "at", "or", "be", "as", "no", "it", "he", "his", "her", "mr"}
_PUNCT = ".,()“”\"'’‘;:-–&!?[]/"


# Common Kruti Dev words that are also English dictionary words.
_KRUTI_COLLISIONS = {"uke", "irk", "firk", "cuke", "ugh", "dey", "thou", "flag", "fey", "fot", "lat",
                     "lar", "ist", "bap", "gal", "turk", "budh", "leu", "ges", "coky", "flaxy", "vady"}


def _is_dict(w: str) -> bool:
    if w in _KRUTI_COLLISIONS:
        return False
    w = w.lower()
    if w in _WORDS:
        return True
    for suf, cut in (("ies", "y"), ("es", ""), ("s", ""), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"), ("ly", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and (w[: -len(suf)] + cut) in _WORDS:
            return True
    return False


_ABBR = re.compile(r"(?:[A-Z]{1,3}\.){1,4}[A-Z]?|[A-Z]{2,5}(?:/[A-Z]{2,5})*|Sd/-|No\.?|Mr\.?|Dr\.?|Spl\.?|Exh\.?|Ext\.?|Vs\.?|Sri|Smt\.?")


def _token_kind(tok: str) -> str:
    """'en' English word, 'abbr' abbreviation, 'weak' number/short word, 'kr' Kruti."""
    core = tok.strip(_PUNCT.replace(".", "")).rstrip(".,") or tok
    bare = core.strip(_PUNCT)
    if not bare:
        return "weak"
    if re.fullmatch(r"[A-Za-z]{3,}", bare) and _is_dict(bare):
        return "en"
    if _ABBR.fullmatch(core) or _ABBR.fullmatch(bare):
        return "abbr"
    # Proper names in English ("Sandeep", "Paswan"): neutral, so they neither
    # break nor make an English run. Kruti capitals are mostly followed by "k" (Hk, Lk).
    if re.fullmatch(r"[A-Z][a-z]{2,}", bare) and bare[1] != "k" and re.search(r"[aeiou]", bare[1:]) \
            and not re.search(r"k[a-z]*k|[a-z]k[^aeiou]", bare):
        return "weak"
    if (bare.lower() in _SHORT_EN
            or re.fullmatch(r"\(?[ivxIVX]{1,4}\)?|\d+(?:[.,/:-]\d+)*|\d+”?X\d+(/\d+)?”?", bare)):
        return "weak"
    return "kr"


def convert_line(line: str) -> str:
    """Convert one line, leaving runs of English (2+ dictionary words) as they are."""
    line = line.replace("\xa0", " ")
    toks = re.split(r"(\s+)", line)
    kinds = [_token_kind(t) if t and not t.isspace() else "space" for t in toks]
    # English runs: spans of English-ish tokens with 2+ English words or abbreviations.
    english = [False] * len(toks)
    i = 0
    while i < len(toks):
        if kinds[i] in ("en", "abbr", "weak"):
            j = i
            while j < len(toks) and kinds[j] in ("en", "abbr", "weak", "space"):
                j += 1
            run = kinds[i:j]
            has_num = any(re.search(r"\d", toks[x]) for x in range(i, j))
            if (run.count("en") >= 2 or (run.count("en") >= 1 and run.count("abbr") >= 1)
                    or run.count("abbr") >= 2 or (run.count("abbr") >= 1 and has_num)):
                for x in range(i, j):
                    english[x] = True
            i = j
        else:
            i += 1
    out, buf, first = [], [], True
    for t, is_en in zip(toks, english):
        if is_en:
            if buf:
                out.append(_kruti_chunk("".join(buf), first))
                buf, first = [], False
            out.append(t)
            first = False if t.strip() else first
        else:
            buf.append(t)
    if buf:
        out.append(_kruti_chunk("".join(buf), first))
    return "".join(out)


def _kruti_chunk(text: str, at_line_start: bool) -> str:
    # pypdf drops a "?" (half घ) at the start of a line; no Hindi word starts with ा.
    if at_line_start and text.lstrip().startswith("k"):
        i = len(text) - len(text.lstrip())
        text = text[:i] + "?" + text[i:]
    return convert_kruti(text)


def is_english_line(line: str) -> bool:
    """Most words English (or abbreviations/numbers), and no clear Kruti words."""
    if len(_KRUTI_HINT.findall(line)) >= 2:
        return False
    kinds = [_token_kind(t) for t in line.split()]
    en, kr = kinds.count("en") + kinds.count("abbr"), kinds.count("kr")
    if en == 0:
        return kr == 0 and any(re.search(r"[A-Za-z]{2}", t) for t in line.split())
    return en >= kr


def convert(text: str) -> str:
    """Convert a PDF's text layer: Kruti Dev parts to Unicode, English left alone.

    Page footers ("Page 3 of 31") are dropped. In a document that is mostly
    Kruti Dev every line is processed (short table cells like "eanhi" are
    Kruti); otherwise only lines that look like Kruti Dev are.
    """
    global _CURRENT
    _CURRENT = choose_quote_map(text)
    try:
        return _convert_body(text)
    finally:
        _CURRENT = MAP


def choose_quote_map(text: str) -> dict[str, str]:
    """Pick the curly-quote reading (श or ष) that yields more common words."""
    global _CURRENT
    if not any(q in text for q in "’”“"):
        return MAP
    best, best_score = MAP, -1
    try:
        for sha in ("", "’", "”", "“", "’”", "’“", "”“", "’”“"):
            trial = {**MAP, **{q: ("श्" if q in sha else "ष्") for q in "’”“"}}
            _CURRENT = trial
            words = re.findall(r"[\u0900-\u097f]+", _convert_body(text))
            score = sum(w in _SHA_WORDS or w in _SSA_WORDS for w in words)
            if score > best_score:
                best, best_score = trial, score
    finally:
        _CURRENT = MAP
    return best


def convert_pages(pages: list[str]) -> list[str]:
    """Convert page by page, with one curly-quote reading for the whole document."""
    global _CURRENT
    _CURRENT = choose_quote_map("\n".join(pages))
    try:
        return [_convert_body(p) for p in pages]
    finally:
        _CURRENT = MAP


def _convert_body(text: str) -> str:
    lines = [_FOOTER.sub(" ", l).rstrip() if _FOOTER.search(l) else l for l in text.split("\n")]
    mostly_kruti = sum(is_kruti_line(l) for l in lines) > sum(is_english_line(l) for l in lines)
    out = []
    for line in lines:
        if is_english_line(line) or not (mostly_kruti or is_kruti_line(line)):
            out.append(line.replace("\xa0", " "))
        else:
            out.append(convert_line(line))
    return "\n".join(out)


def pdf_text(path: str) -> str:
    import logging
    from pypdf import PdfReader
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)


def quality(text: str) -> dict:
    """Rough checks on converted text: share of malformed Hindi words, leftovers."""
    words = re.findall(r"[ऀ-ॿ]+", text)
    malformed = [w for w in words if re.match(r"[ा-्ँ-ः़]", w)
                 or re.search(r"[ा-ौ]ं?[ा-ौ]", w)]
    english_as_hindi = [w for w in words if len(w) > 3 and w.endswith("ण्")]
    return {"hindi_words": len(words), "malformed": len(malformed),
            "english_converted_by_mistake": len(english_as_hindi),
            "malformed_pct": round(100 * len(malformed) / max(1, len(words)), 2)}


def convert_cases(root: str) -> None:
    """Convert every Kruti Dev case under <root>/cases into <root>/work/<id>/original.hi.txt."""
    import csv
    import json
    from pathlib import Path
    base = Path(root)
    rows = []
    for d in sorted((base / "cases").iterdir()):
        meta_path = d / "metadata.draft.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if "Kruti" not in str(meta.get("_notes", {}).get("font", "")):
            continue
        text = convert(pdf_text(str(d / "source.pdf")))
        out = base / "work" / d.name
        out.mkdir(parents=True, exist_ok=True)
        (out / "original.hi.txt").write_text(text, encoding="utf-8")
        q = quality(text)
        rows.append({"case_id": d.name, **q})
        print(f"{d.name}: {q['hindi_words']} words, {q['malformed_pct']}% malformed", file=sys.stderr)
    if rows:
        with open(base / "work" / "conversion_report.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "--cases":
        convert_cases(args[1] if len(args) > 1 else ".")
        sys.exit(0)
    raw = pdf_text(args[1]) if args[0] == "--pdf" else open(args[0], encoding="utf-8").read()
    sys.stdout.write(convert(raw))
