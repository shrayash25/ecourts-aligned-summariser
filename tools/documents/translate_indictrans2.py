#!/usr/bin/env python3
"""Translate the regional originals into cases/<id>/text.en.md with IndicTrans2.

Input:  work/<id>/original.<lang>.md   (numbered: paragraph 0, then "[n] text")
Output: cases/<id>/text.en.md          (same [n] numbers: English [n] = original [n])

Model: ai4bharat/indictrans2-indic-en-dist-200M, run locally (MPS on Apple
silicon, else CPU). The model is gated on Hugging Face: accept its terms on the
model page and run `hf auth login` once.

Citations: Latin-script runs (case citations such as "(2019) 5 SCC 1", "AIR
2019 SC 123", acronyms, names already in English) and complex numbers such as
"302/34" or "3(2)(va)" are swapped for <IDn> placeholders before translation
and put back afterwards, so they come out exactly as written. Common Hindi
transliterations (एससीसी -> SCC, एआईआर -> AIR, ...) are turned into Latin first.

Translations are cached per paragraph in work/<id>/translation.json, so an
interrupted run resumes where it stopped.

    python translate_indictrans2.py                 # all regional cases
    python translate_indictrans2.py SC-2021-0002    # some
    python translate_indictrans2.py --beams 1 ...   # faster, slightly worse
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = "ai4bharat/indictrans2-indic-en-dist-200M"
FLORES = {"hi": "hin_Deva", "mr": "mar_Deva", "pa": "pan_Guru", "te": "tel_Telu", "ta": "tam_Taml",
          "ml": "mal_Mlym", "gu": "guj_Gujr", "bn": "ben_Beng", "or": "ory_Orya", "kn": "kan_Knda",
          "ur": "urd_Arab", "as": "asm_Beng"}
METHOD = f"IndicTrans2 ({MODEL}), sentence by sentence, paragraph-aligned; citations kept verbatim with placeholders"

# ------------------------------------------------------------ protection

# Hindi/Marathi transliterations of reporter names -> Latin, before protection.
TRANSLIT = [
    (r"एस\.?\s?सी\.?\s?सी\.?", "SCC"), (r"ए\.?\s?आई\.?\s?आर\.?", "AIR"), (r"एस\.?\s?सी\.?\s?आर\.?", "SCR"),
    (r"ऑनलाइन", "OnLine"), (r"आईएनएससी", "INSC"), (r"क्रि\.?\s?एल\.?\s?जे\.?", "Cri LJ"),
]
CITATION = re.compile(
    r"\(\d{4}\)\s*\d+\s*SCC\s*\d+|\[\d{4}\]\s*\d+\s*S\.?C\.?R\.?\s*\d+|AIR\s*\d{4}\s*S\.?C\.?\s*\d+|"
    r"\d{4}\s*INSC\s*\d+|\d{4}\s*SCC\s*OnLine\s*\w+\s*\d+|\(\d{4}\)\s*\d+\s*SCR\s*\d+")
# Any run of Latin-script text with at least two letters (names, acronyms, quoted English),
# or a number with internal structure (302/34, 3(2)(va), 16.11.2021, 2(1)(d)).
LATIN = re.compile(r"[A-Za-z][A-Za-z0-9.&'/\-]*(?:[ ,]+[A-Za-z0-9][A-Za-z0-9.&'/\-]*)*")
NUMBERY = re.compile(r"\d+(?:\s?[/.\-]\s?\d+|\([0-9a-z]{1,4}\))+[A-Za-z]?(?:\([0-9a-z]{1,4}\))*")
PROTECT = re.compile("|".join(f"(?:{x.pattern})" for x in (CITATION, LATIN, NUMBERY)))
PH = re.compile(r"[<\[(]\s*(?:ID|id|Id)\s*(\d{3,5})\s*[>\])]")


def protect(text: str, lang: str) -> tuple[str, dict[str, str]]:
    if lang in ("hi", "mr"):
        for pat, rep in TRANSLIT:
            text = re.sub(pat, rep, text)
    keep: dict[str, str] = {}

    def sub(m: re.Match) -> str:
        s = m.group(0).strip()
        if len(re.sub(r"[^A-Za-z0-9]", "", s)) < 2:
            return m.group(0)
        key = f"<ID{100 + len(keep)}>"
        keep[key] = s
        return f" {key} "

    text = PROTECT.sub(sub, text)   # one pass, so placeholders are never re-protected
    return re.sub(r"\s+", " ", text).strip(), keep


def restore(text: str, keep: dict[str, str]) -> tuple[str, int]:
    used = set()

    def put(m: re.Match) -> str:
        key = f"<ID{m.group(1)}>"
        if key in keep:
            used.add(key)
            return keep[key]
        return m.group(0)

    # tidy the model's spacing first, so restored citations stay exactly as written
    text = re.sub(r"\s+([,.;:)])", r"\1", re.sub(r"\s+", " ", text))
    out = PH.sub(put, text)
    lost = [k for k in keep if k not in used]
    if lost:  # model dropped a placeholder: append what it held, so nothing is lost
        out += " [" + "; ".join(keep[k] for k in lost) + "]"
    return out.strip(), len(lost)


# ------------------------------------------------------------ sentences

SENT_END = re.compile(r"(?<=[।॥?!.])\s+")
DANDA_END = re.compile(r"(?<=[।॥?!])\s+")
DANDA_LANGS = {"hi", "mr", "pa", "bn", "or", "as"}   # these end sentences with ।, so "." is an abbreviation


def sentences(text: str, max_chars: int = 400, lang: str = "") -> list[str]:
    parts, cur = [], ""
    for piece in (DANDA_END if lang in DANDA_LANGS else SENT_END).split(text):
        cur = f"{cur} {piece}".strip() if cur else piece
        # don't break after an abbreviation or initial ("ए.", "No.", "v.", "<ID101>.")
        last = cur.rstrip(".").split(" ")[-1] if cur.endswith(".") else ""
        if cur.endswith(".") and ((len(last) <= 3 and not last.isdigit()) or "." in last):
            continue
        parts.append(cur)
        cur = ""
    if cur:
        parts.append(cur)
    merged = []
    for s in parts:  # a bare "3." or "(ii)" belongs to the next sentence
        if merged and re.fullmatch(r"\(?[0-9ivx]{1,4}[.)]", merged[-1]):
            merged[-1] = f"{merged[-1]} {s}"
        else:
            merged.append(s)
    out = []
    for s in merged:  # the model takes about 256 tokens: cut long sentences at ; or ,
        while len(s) > max_chars:
            cut = max(s.rfind("; ", 0, max_chars), s.rfind(", ", 0, max_chars), s.rfind(" ", 0, max_chars))
            cut = cut if cut > max_chars // 3 else max_chars
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            out.append(s)
    return out


# ------------------------------------------------------------ model

class Translator:
    def __init__(self, beams: int, batch: int):
        import torch
        from IndicTransToolkit.processor import IndicProcessor
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        self.torch = torch
        self.device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(MODEL, trust_remote_code=True).to(self.device).eval()
        self.ip = IndicProcessor(inference=True)
        self.beams, self.batch = beams, batch

    def __call__(self, sents: list[str], lang: str) -> list[str]:
        out: list[str] = [""] * len(sents)
        order = sorted(range(len(sents)), key=lambda i: len(sents[i]))  # similar lengths batch well
        for k in range(0, len(order), self.batch):
            idx = order[k:k + self.batch]
            pre = self.ip.preprocess_batch([sents[i] for i in idx], src_lang=FLORES[lang], tgt_lang="eng_Latn")
            enc = self.tok(pre, truncation=True, padding="longest", max_length=256, return_tensors="pt").to(self.device)
            with self.torch.no_grad():
                gen = self.model.generate(**enc, num_beams=self.beams, max_length=320, use_cache=True)
            dec = self.tok.batch_decode(gen, skip_special_tokens=True, clean_up_tokenization_spaces=True)
            for i, t in zip(idx, self.ip.postprocess_batch(dec, lang="eng_Latn")):
                out[i] = t
        return out


# ------------------------------------------------------------ cases

def parse(md: str) -> tuple[list[str], list[tuple[int, str]]]:
    blocks = re.split(r"\n\s*\n", md.strip())
    head, paras = [], []
    for b in blocks:
        m = re.match(r"^\[(\d+)\]\s*(.*)$", b, re.S)
        if m:
            paras.append((int(m.group(1)), re.sub(r"\s+", " ", m.group(2)).strip()))
        elif not paras:
            head += [l.strip() for l in b.split("\n") if l.strip()]
        else:  # stray block after a paragraph: keep it with that paragraph
            paras[-1] = (paras[-1][0], paras[-1][1] + " " + re.sub(r"\s+", " ", b).strip())
    return head, paras


def is_english(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters) / len(letters) > 0.9


def translate_text(text: str, lang: str, tr: Translator) -> tuple[str, int, int]:
    prot, keep = protect(text, lang)
    sents = sentences(prot, lang=lang)
    en = tr(sents, lang) if sents else []
    joined, lost = restore(" ".join(en), keep)
    return joined, len(sents), lost


CITE_EN = re.compile(r"\(\d{4}\)\s*\d+\s*SCC\s*\d+|AIR\s*\d{4}\s*S\.?C\.?\s*\d+|\d{4}\s*INSC\s*\d+|"
                     r"\[\d{4}\]\s*\d+\s*S\.?C\.?R\.?|\d{4}\s*SCC\s*OnLine")


def do_case(case_dir: Path, tr: Translator, out_name: str | None = None) -> dict:
    meta_p = case_dir / "metadata.draft.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    lang = meta["language_original"]
    w = ROOT / "work" / case_dir.name
    src = w / f"original.{lang}.md"
    head, paras = parse(src.read_text(encoding="utf-8"))
    cache_p = w / "translation.json"
    cache = json.loads(cache_p.read_text(encoding="utf-8")) if cache_p.exists() else {}
    t0, n_sents, n_lost = time.time(), 0, 0

    def get(key: str, text: str) -> str:
        nonlocal n_sents, n_lost
        if key not in cache or cache[key]["src"] != text:
            en, ns, lost = translate_text(text, lang, tr)
            cache[key] = {"src": text, "en": en, "sents": ns, "lost": lost}
            cache_p.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
        n_sents += cache[key]["sents"]
        n_lost += cache[key]["lost"]
        return cache[key]["en"]

    p0 = []
    for i, line in enumerate(head):
        p0.append(line if is_english(line) else get(f"h{i}", line))
    out = ["\n".join(p0), ""]
    for n, text in paras:
        out += [f"[{n}] {get(str(n), text)}", ""]
    md = "\n".join(out).rstrip() + "\n"
    if out_name:
        (w / f"{out_name}.en.md").write_text(md, encoding="utf-8")
    else:
        (case_dir / "text.en.md").write_text(md, encoding="utf-8")
        meta["translation_method"] = METHOD
        meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    src_text = src.read_text(encoding="utf-8")
    ref_cites = ""
    ref = ROOT / "reference" / case_dir.name / "official_en.pdf"
    if ref.exists():
        from pypdf import PdfReader
        ref_cites = len(CITE_EN.findall("\n".join(p.extract_text() or "" for p in PdfReader(ref).pages)))
    return {"case_id": case_dir.name, "lang": lang, "paragraphs": len(paras), "sentences": n_sents,
            "seconds": round(time.time() - t0), "placeholders_dropped_by_model": n_lost,
            "citations_in_original": len(CITE_EN.findall(src_text)), "citations_in_text_en": len(CITE_EN.findall(md)),
            "citations_in_official_en": ref_cites, "src_chars": len(src_text), "en_words": len(md.split())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--beams", type=int, default=4)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--out", help="write work/<id>/<OUT>.en.md instead of cases/<id>/text.en.md")
    a = ap.parse_args()
    todo = []
    for d in sorted((ROOT / "cases").iterdir()):
        mp = d / "metadata.draft.json"
        if not mp.exists() or (a.cases and d.name not in a.cases):
            continue
        lang = json.loads(mp.read_text(encoding="utf-8"))["language_original"]
        if lang != "en" and (ROOT / "work" / d.name / f"original.{lang}.md").exists():
            todo.append(d)
    todo.sort(key=lambda d: (ROOT / "work" / d.name).stat().st_size)
    tr = Translator(a.beams, a.batch)
    rep_p = ROOT / "work" / "translation_report.csv"
    rows = {}
    if rep_p.exists():
        rows = {r["case_id"]: r for r in csv.DictReader(open(rep_p, encoding="utf-8"))}
    for d in todo:
        try:
            r = do_case(d, tr, a.out)
        except Exception as e:  # keep going; report the failure
            r = {"case_id": d.name, "error": f"{type(e).__name__}: {e}"}
        rows[d.name] = r
        print(f"{d.name}: {r.get('paragraphs', '-')} paras, {r.get('sentences', '-')} sentences, "
              f"{r.get('seconds', '-')}s, citations {r.get('citations_in_original', '-')}->{r.get('citations_in_text_en', '-')} "
              f"(official {r.get('citations_in_official_en', '-')}) {r.get('error', '')}", file=sys.stderr, flush=True)
        fields = list(dict.fromkeys(k for x in rows.values() for k in x))
        with open(rep_p, "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=fields)
            wr.writeheader()
            wr.writerows(sorted(rows.values(), key=lambda x: x["case_id"]))


if __name__ == "__main__":
    main()
