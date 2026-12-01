"""Build the offline data the UI needs for demo mode and for the study.

Reads the case packages (data/cases) and a stimulus source file, and writes:

  ui/data/demo.json            all case summaries, corpus statistics, and the full paragraph
                               text of every case a stimulus refers to
  ui/data/stimuli.<name>.json  the stimulus set with every grounded answer expanded into the
                               exact POST /chat response shape (quotes, titles, dates, URLs
                               filled in from the case packages)

Every grounded sentence is checked against its cited paragraphs: a number or a citation-like
token that does not appear in the cited text is reported as a warning, which is the same rule as
the backend's legal reference firewall (R20). Fix warnings before a study session.

Run from the repo root (standard library only):

    python3 study/build_fixtures.py                       # pilot stimuli
    python3 study/build_fixtures.py --stimuli study/stimuli/real.src.json --name real
"""

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DISCLAIMER = "AI-generated. Not legal advice. Check the cited source."
STATS_NOTE = "Counts describe this sample of indexed judgments only, not Indian courts in general."
LANGUAGES = {
    "en": "English",
    "hi": "Hindi",
    "pa": "Punjabi",
    "ml": "Malayalam",
    "mr": "Marathi",
    "te": "Telugu",
    "ta": "Tamil",
    "gu": "Gujarati",
    "bn": "Bengali",
    "or": "Odia",
    "kn": "Kannada",
    "as": "Assamese",
    "ur": "Urdu",
}


def load_parser():
    """Use the backend's own paragraph parser so paragraph numbers match the index exactly."""
    path = ROOT / "src" / "ecourts_rag" / "ingest" / "paragraphs.py"
    spec = importlib.util.spec_from_file_location("paragraphs", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["paragraphs"] = mod  # dataclasses needs the module registered
    spec.loader.exec_module(mod)
    return mod.parse_paragraphs


def summary_fields(m: dict) -> dict:
    return {
        "case_id": m["case_id"],
        "title": m["title"],
        "court": m["court"],
        "decision_date": m["decision_date"],
        "case_type": m["case_type"],
        "category": m["category"],
        "outcome": m["outcome"],
        "language_original": m["language_original"],
        "language_name": LANGUAGES.get(m["language_original"], m["language_original"]),
        "is_translation": m["language_original"] != "en",
        "translation_method": m.get("translation_method"),
        "neutral_citation": m.get("neutral_citation"),
        "case_number": m.get("case_number"),
        "bench": m.get("bench", []),
        "statutes": m.get("statutes", []),
        "source_url": m["source_url"],
        "summary": m.get("summary", ""),
        "summary_method": m.get("summary_method", ""),
    }


def counts(values) -> list[dict]:
    return [{"key": str(k), "count": n} for k, n in Counter(values).most_common()]


def norm_digits(s: str) -> str:
    return re.sub(r"[^0-9]", "", s)


def check_sentence(text: str, cited: str) -> list[str]:
    """Numbers and citation-like tokens in a sentence must appear in the cited text."""
    problems = []
    cited_digits = norm_digits(cited)
    for num in re.findall(r"\d[\d,]*\d|\d", text):
        d = norm_digits(num)
        if len(d) >= 2 and d not in cited_digits:
            problems.append(f"number {num!r} not in cited paragraphs")
    for ref in re.findall(r"(?:Section|Article|Order)\s+\d+[A-Z]?", text):
        if ref.lower() not in cited.lower():
            problems.append(f"reference {ref!r} not in cited paragraphs")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--cases", default=str(ROOT / "data" / "cases"))
    ap.add_argument("--stimuli", default=str(ROOT / "study" / "stimuli" / "pilot.src.json"))
    ap.add_argument("--name", default="pilot")
    ap.add_argument("--out", default=str(ROOT / "ui" / "data"))
    args = ap.parse_args()

    parse_paragraphs = load_parser()
    cases_dir, out = Path(args.cases), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    meta: dict[str, dict] = {}
    for f in sorted(cases_dir.glob("*/metadata.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        meta[m["case_id"]] = m
    if not meta:
        print(f"No case packages under {cases_dir}", file=sys.stderr)
        return 1

    src = json.loads(Path(args.stimuli).read_text(encoding="utf-8"))
    items = [src["practice"], *src["tasks"]] if src.get("practice") else list(src["tasks"])
    needed = {t["case_id"] for t in items}
    for t in items:  # recorded live answers may cite other judgments too
        for a in t.get("answers", {}).values():
            needed |= {
                c["case_id"]
                for c in a.get("response", {}).get("citations", [])
                if c["case_id"] in meta
            }
    needed = sorted(needed)

    texts: dict[str, list[dict]] = {}
    for cid in needed:
        if cid not in meta:
            print(f"ERROR: stimulus case {cid} is not in {cases_dir}", file=sys.stderr)
            return 1
        parsed = parse_paragraphs((cases_dir / cid / "text.en.md").read_text(encoding="utf-8"))
        if parsed.errors:
            print(f"ERROR: {cid}: {parsed.errors}", file=sys.stderr)
            return 1
        texts[cid] = [{"n": n, "text": t} for n, t in sorted(parsed.paragraphs.items())]

    warnings: list[str] = []

    def grounded_response(task: dict, system: str = "grounded") -> dict:
        cid = task["case_id"]
        m = meta[cid]
        paras = {p["n"]: p["text"] for p in texts[cid]}
        citations: dict[str, dict] = {}
        sentences = []
        for i, s in enumerate(task["answers"][system]["sentences"]):
            ids = []
            for n in s["paras"]:
                if n not in paras:
                    raise SystemExit(f"ERROR: {task['id']} sentence {i}: no paragraph {n} in {cid}")
                chunk_id = f"{cid}#p{n}"
                ids.append(chunk_id)
                citations.setdefault(
                    chunk_id,
                    {
                        "chunk_id": chunk_id,
                        "case_id": cid,
                        "case_title": m["title"],
                        "court": m["court"],
                        "decision_date": m["decision_date"],
                        "paragraphs": [n],
                        "quote": paras[n],
                        "is_translation": m["language_original"] != "en",
                        "source_url": m["source_url"],
                    },
                )
            cited_text = " ".join(paras[n] for n in s["paras"])
            for p in check_sentence(s["text"], cited_text):
                flag = "" if s["support"] == "supported" else " (sentence is marked unverified)"
                warnings.append(f"{task['id']} sentence {i}: {p}{flag}")
            sentences.append({"text": s["text"], "citations": ids, "support": s["support"]})
        return {
            "status": "answered",
            "refusal_reason": None,
            "message": None,
            "sentences": sentences,
            "citations": list(citations.values()),
            "ai_generated": True,
            "disclaimer": DISCLAIMER,
            "request_id": f"{args.name}-{task['id']}-{system}",
            "session_id": "fixture",
            "model": "fixture",
            "prompt_version": src.get("version", args.name),
        }

    def resolve(task: dict) -> dict:
        """Answers come in three shapes: hand-authored sentences (pilot), a recorded POST /chat
        response (build_stimuli.py), or free text (the baseline)."""
        t = json.loads(json.dumps(task))
        for system, a in t["answers"].items():
            if a.get("implied") in (None, "", "TODO"):
                warnings.append(f"{task['id']} {system}: 'implied' is not coded yet")
            if "sentences" in a:
                t["answers"][system] = {
                    "implied": a["implied"],
                    "errors": a.get("errors", []),
                    "response": grounded_response(task, system),
                }
            elif "response" in a:
                for c in a["response"].get("citations", []):
                    have = (
                        {p["n"] for p in texts.get(c["case_id"], [])}
                        if c["case_id"] in texts
                        else None
                    )
                    if c["case_id"] not in meta:
                        warnings.append(f"{task['id']} {system}: cites unknown case {c['case_id']}")
                    elif have is not None and not set(c["paragraphs"]) <= have:
                        warnings.append(
                            f"{task['id']} {system}: cites missing paragraphs "
                            f"{c['paragraphs']} in {c['case_id']}"
                        )
        t["case"] = summary_fields(meta[task["case_id"]])
        return t

    stimuli = {
        "version": src.get("version", args.name),
        "note": src.get("note", ""),
        "error_codes": src.get("error_codes", {}),
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "practice": resolve(src["practice"]) if src.get("practice") else None,
        "tasks": [resolve(t) for t in src["tasks"]],
        "demo_extras": [
            {
                **x,
                "response": {
                    "sentences": [],
                    "citations": [],
                    "ai_generated": True,
                    "disclaimer": DISCLAIMER,
                    "request_id": f"{args.name}-{x['id']}",
                    "session_id": "fixture",
                    "model": "fixture",
                    "prompt_version": src.get("version", args.name),
                    **x["response"],
                },
            }
            for x in src.get("demo_extras", [])
        ],
    }

    all_meta = list(meta.values())
    demo = {
        "built_at": stimuli["built_at"],
        "note": "Offline demo data built from the case packages. Full text is bundled only for "
        "the cases the stimuli use; other cases show metadata and the AI-generated summary.",
        "disclaimer": DISCLAIMER,
        "stats": {
            "total_cases": len(all_meta),
            "by_case_type": counts(m["case_type"] for m in all_meta),
            "by_category": counts(m["category"] for m in all_meta),
            "by_court": counts(m["court"] for m in all_meta),
            "by_year": sorted(
                counts(m["decision_date"][:4] for m in all_meta), key=lambda c: c["key"]
            ),
            "by_language": counts(m["language_original"] for m in all_meta),
            "by_outcome": counts(m["outcome"] for m in all_meta),
            "note": STATS_NOTE,
        },
        "languages": LANGUAGES,
        "cases": [
            {**summary_fields(m), "has_text": m["case_id"] in texts}
            for m in sorted(
                all_meta, key=lambda m: (m["decision_date"], m["case_id"]), reverse=True
            )
        ],
        "texts": texts,
    }

    (out / "demo.json").write_text(json.dumps(demo, ensure_ascii=False), encoding="utf-8")
    (out / f"stimuli.{args.name}.json").write_text(
        json.dumps(stimuli, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"Wrote {out / 'demo.json'} ({len(all_meta)} cases, {len(texts)} with full text)")
    print(f"Wrote {out / f'stimuli.{args.name}.json'} ({len(stimuli['tasks'])} tasks)")
    for w in warnings:
        print(f"WARNING: {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
