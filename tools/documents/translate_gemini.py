#!/usr/bin/env python3
"""Translate the regional originals into English with the Gemini API.

Input:  work/<id>/original.<lang>.md   (numbered: paragraph 0, then "[n] text")
Output: cases/<id>/text.en.md          (same [n] numbers), or with --out NAME:
        work/<id>/NAME.en.md            (for comparisons; metadata left alone)

Key: GEMINI_API_KEY in the environment, or a line GEMINI_API_KEY=... in
documents/.env. The key is sent only in the request header.

Several paragraphs go in one request as JSON {"1": "...", "2": "..."}; the
model must return the same keys, so [n] stays [n]. Results are cached per
paragraph in work/<id>/translation.gemini.json, so a run stopped by the daily
quota resumes where it stopped. On a rate limit it waits as the API says; when
the daily quota is used up it stops and says so.

    python translate_gemini.py                     # all regional cases
    python translate_gemini.py SC-2021-0002        # some
    python translate_gemini.py --model gemini-x-flash ...
    python translate_gemini.py --list-models
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://generativelanguage.googleapis.com/v1beta"
LANG = {"hi": "Hindi", "mr": "Marathi", "pa": "Punjabi", "te": "Telugu", "ta": "Tamil", "ml": "Malayalam",
        "gu": "Gujarati", "bn": "Bengali", "or": "Odia", "kn": "Kannada", "ur": "Urdu", "as": "Assamese"}
BATCH_CHARS = 9000
PROMPT_VERSION = "v1"

SYSTEM = """You translate Indian court judgments from {lang} into English for a legal research corpus.

Input: a JSON object mapping paragraph keys to {lang} text. Output: a JSON object with exactly the same keys, each holding the English translation of that paragraph only.

Rules:
- Translate faithfully and completely. Do not summarise, merge, split, reorder, add or omit content. No notes or comments.
- Use the formal register of Indian court judgments ("learned counsel", "impugned judgment", "appellant", "respondent").
- Citations must come out in their standard English form, exactly: e.g. "(2014) 3 SCC 183", "AIR 1965 SC 1234", "[2019] 6 SCR 437", "2023 INSC 12", "2021 SCC OnLine SC 45". Reporter names written in {lang} script (such as the {lang} spelling of SCC or AIR) must be written as the English abbreviation.
- Keep every number, date, section, article, rule and case number exactly (e.g. "Section 24(2)", "302/34", "16.11.2021", "Civil Appeal No. 361 of 2023"). Keep sub-paragraph numbers such as "2.1" or "(a)" where they appear.
- Case names and party names: use the usual English spelling. Text already in English stays as it is.
- The text may come from OCR and contain stray characters or garbled words. Ignore obvious OCR junk; where a word is garbled, translate what is clearly meant. Do not invent content.
- Return only the JSON object."""


def api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GEMINI_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("No key: set GEMINI_API_KEY, or put GEMINI_API_KEY=... in documents/.env")
    return key


def call(path: str, key: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(f"{API}/{path}", data=json.dumps(body).encode() if body else None,
                                 headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                                 method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def models(key: str) -> list[str]:
    out, token = [], ""
    while True:
        d = call("models?pageSize=200" + (f"&pageToken={token}" if token else ""), key)
        out += [m["name"].split("/", 1)[1] for m in d.get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])]
        token = d.get("nextPageToken", "")
        if not token:
            return out


def pick_model(key: str) -> str:
    """Newest stable Flash model (not Lite, not preview/experimental), else any Flash."""
    names = models(key)

    def version(n: str) -> tuple:
        return tuple(int(x) for x in re.findall(r"\d+", n.split("-flash")[0])[:2]) or (0,)
    flash = [n for n in names if "flash" in n and "lite" not in n and not re.search(r"image|tts|audio|live|thinking", n)]
    stable = [n for n in flash if not re.search(r"preview|exp|\d{2}-\d{2}", n)]
    pool = stable or flash
    if not pool:
        sys.exit(f"No Flash model available to this key. Models: {names[:20]}")
    return sorted(pool, key=lambda n: (version(n), "latest" not in n))[-1]


class DailyQuota(Exception):
    pass


def generate(key: str, model: str, lang: str, items: dict[str, str]) -> dict[str, str]:
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM.format(lang=LANG[lang])}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(items, ensure_ascii=False)}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json",
                             "responseSchema": {"type": "OBJECT",
                                                "properties": {k: {"type": "STRING"} for k in items},
                                                "required": list(items)}},
    }
    for attempt in range(8):
        try:
            d = call(f"models/{model}:generateContent", key, body)
            text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
            out = json.loads(text)
            missing = [k for k in items if not str(out.get(k, "")).strip()]
            if missing:
                raise ValueError(f"missing keys {missing}")
            return {k: re.sub(r"\s+", " ", str(out[k])).strip() for k in items}
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            if e.code == 429:
                if "PerDay" in msg or "per day" in msg.lower():
                    raise DailyQuota(msg[:300])
                m = re.search(r'"retryDelay":\s*"(\d+)', msg)
                wait = int(m.group(1)) + 2 if m else 30 * (attempt + 1)
                print(f"  rate limited, waiting {wait}s", file=sys.stderr, flush=True)
                time.sleep(wait)
            elif e.code >= 500:
                time.sleep(15 * (attempt + 1))
            else:
                raise RuntimeError(f"HTTP {e.code}: {msg[:300]}")
        except (ValueError, KeyError, IndexError, json.JSONDecodeError) as e:
            print(f"  bad response ({e}), retrying", file=sys.stderr, flush=True)
            time.sleep(5)
    raise RuntimeError("gave up after 8 attempts")


def parse(md: str):
    blocks = re.split(r"\n\s*\n", md.strip())
    head, paras = [], []
    for b in blocks:
        m = re.match(r"^\[(\d+)\]\s*(.*)$", b, re.S)
        if m:
            paras.append((int(m.group(1)), re.sub(r"\s+", " ", m.group(2)).strip()))
        elif not paras:
            head += [l.strip() for l in b.split("\n") if l.strip()]
        else:
            paras[-1] = (paras[-1][0], paras[-1][1] + " " + re.sub(r"\s+", " ", b).strip())
    return head, paras


def is_english(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters) / len(letters) > 0.9


def split_long(text: str, limit: int = BATCH_CHARS) -> list[str]:
    """A paragraph longer than one request: cut at sentence ends."""
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for s in re.split(r"(?<=[।॥?!.])\s+", text):
        if cur and len(cur) + len(s) > limit:
            parts.append(cur)
            cur = ""
        cur = f"{cur} {s}".strip()
    return parts + ([cur] if cur else [])


def do_case(case_dir: Path, key: str, model: str, out_name: str | None) -> dict:
    meta_p = case_dir / "metadata.draft.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    lang = meta["language_original"]
    w = ROOT / "work" / case_dir.name
    head, paras = parse((w / f"original.{lang}.md").read_text(encoding="utf-8"))
    cache_p = w / "translation.gemini.json"
    cache = json.loads(cache_p.read_text(encoding="utf-8")) if cache_p.exists() else {}
    tag = f"{model}|{PROMPT_VERSION}"

    # units to translate: key -> source text (long paragraphs split into n#1, n#2 ...)
    units: dict[str, str] = {}
    for i, line in enumerate(head):
        if not is_english(line):
            units[f"h{i}"] = line
    for n, text in paras:
        pieces = split_long(text)
        for j, piece in enumerate(pieces):
            units[f"{n}#{j}" if len(pieces) > 1 else str(n)] = piece
    todo = [k for k, v in units.items() if not (k in cache and cache[k]["src"] == v and cache[k]["tag"] == tag)]
    t0, requests = time.time(), 0
    batch: dict[str, str] = {}

    def flush():
        nonlocal batch, requests
        if not batch:
            return
        out = generate(key, model, lang, batch)
        requests += 1
        for k, v in out.items():
            cache[k] = {"src": batch[k], "en": v, "tag": tag}
        cache_p.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
        batch = {}

    for k in todo:
        if batch and sum(map(len, batch.values())) + len(units[k]) > BATCH_CHARS:
            flush()
        batch[k] = units[k]
    flush()

    def en(k: str) -> str:
        return cache[k]["en"]
    p0 = [line if is_english(line) else en(f"h{i}") for i, line in enumerate(head)]
    out = ["\n".join(p0), ""]
    for n, text in paras:
        keys = [k for k in units if k == str(n) or k.startswith(f"{n}#")]
        out += [f"[{n}] " + " ".join(en(k) for k in keys), ""]
    md = "\n".join(out).rstrip() + "\n"
    if out_name:
        (w / f"{out_name}.en.md").write_text(md, encoding="utf-8")
    else:
        (case_dir / "text.en.md").write_text(md, encoding="utf-8")
        meta["translation_method"] = f"Gemini ({model}), prompt {PROMPT_VERSION}, paragraph-aligned JSON; citations kept in English form"
        meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"case_id": case_dir.name, "lang": lang, "model": model, "paragraphs": len(paras),
            "requests": requests, "seconds": round(time.time() - t0), "en_words": len(md.split())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--model")
    ap.add_argument("--out", help="write work/<id>/<OUT>.en.md instead of cases/<id>/text.en.md")
    ap.add_argument("--list-models", action="store_true")
    a = ap.parse_args()
    key = api_key()
    if a.list_models:
        print("\n".join(models(key)))
        return
    model = a.model or pick_model(key)
    print(f"model: {model}", file=sys.stderr)
    todo = []
    for d in sorted((ROOT / "cases").iterdir()):
        mp = d / "metadata.draft.json"
        if not mp.exists() or (a.cases and d.name not in a.cases):
            continue
        lang = json.loads(mp.read_text(encoding="utf-8"))["language_original"]
        if lang != "en" and (ROOT / "work" / d.name / f"original.{lang}.md").exists():
            todo.append(d)
    rep_p = ROOT / "work" / "translation_gemini_report.csv"
    rows = {r["case_id"]: r for r in csv.DictReader(open(rep_p, encoding="utf-8"))} if rep_p.exists() else {}
    for d in todo:
        try:
            r = do_case(d, key, model, a.out)
        except DailyQuota as e:
            print(f"Daily quota used up at {d.name}. Run again tomorrow; finished paragraphs are cached.\n{e}", file=sys.stderr)
            break
        except Exception as e:  # keep going; report the failure
            r = {"case_id": d.name, "error": f"{type(e).__name__}: {e}"}
        rows[d.name] = r
        print(f"{d.name}: {r.get('paragraphs', '-')} paras, {r.get('requests', '-')} requests, "
              f"{r.get('seconds', '-')}s {r.get('error', '')}", file=sys.stderr, flush=True)
        fields = list(dict.fromkeys(k for x in rows.values() for k in x))
        with open(rep_p, "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=fields)
            wr.writeheader()
            wr.writerows(sorted(rows.values(), key=lambda x: x["case_id"]))


if __name__ == "__main__":
    main()
