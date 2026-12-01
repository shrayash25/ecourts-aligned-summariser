"""Analyse the two studies in docs/study-protocol.md. Standard library only.

Study 1 (hallucination, human-validated): annotation files from ui/annotate.html
    -> claim-level hallucination rate per system with Wilson 95% CIs, fabricated-citation and
       wrong-outcome rates, answer-level error rate, relative reduction vs the free-text baseline
       with a task-clustered bootstrap CI, an exact McNemar test on paired answers, and
       inter-annotator agreement (Cohen's kappa per pair, Fleiss' kappa for 3+).
Study 2 (usability and reliance): session files from ui/study.html
    -> SUS, trust and effort per condition; task accuracy; over-reliance (accepting a wrong AI
       answer) and appropriate reliance; verification behaviour; paired Wilcoxon signed-rank
       tests with rank-biserial effect sizes; the usability criterion (SUS >= 68); preference.

Usage (from the repo root):
    python3 study/analysis/analyze.py --annotations results/annotations \
        --sessions results/sessions --stimuli ui/data/stimuli.pilot.json --out results/report.md

Writes a Markdown report and two CSV files (claims.csv, tasks.csv) next to it for R or Python.
Results directories hold participant data: keep them out of git (results/ is ignored).
"""

import argparse
import csv
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

# Strictest first: when annotators disagree, the stricter label counts (PRD R34).
SEVERITY = [
    "fabricated_citation",
    "wrong_outcome",
    "wrong_case",
    "misstated_reasoning",
    "unsupported",
    "correct",
]
ERROR_LABELS = set(SEVERITY) - {"correct"}
SYSTEM_NAMES = {
    "baseline": "Free-text LLM (no retrieval)",
    "rag_noguard": "RAG without guardrails",
    "grounded": "Guarded RAG (this system)",
}
CONDITION_NAMES = {
    "baseline": "Free-text chatbot",
    "grounded": "Grounded tool",
    "verify": "Read-the-source-first mode",
}
SUS_BENCHMARK = 68.0
NAN3 = (float("nan"), float("nan"), float("nan"))


# ---------------------------------------------------------------- statistics helpers
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n == 0:
        return NAN3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - m), min(1.0, c + m)


def binom_two_sided(k: int, n: int) -> float:
    """Exact two-sided binomial test at p = 0.5 (McNemar on discordant pairs)."""
    if n == 0:
        return 1.0
    probs = [math.comb(n, i) / 2**n for i in range(n + 1)]
    return min(1.0, sum(p for p in probs if p <= probs[k] + 1e-12))


def wilcoxon(x: list[float], y: list[float]) -> dict:
    """Paired Wilcoxon signed-rank test (normal approximation with tie correction) and the
    matched-pairs rank-biserial correlation as effect size. Positive r means x > y."""
    d = [a - b for a, b in zip(x, y, strict=True) if a is not None and b is not None and a - b != 0]
    n = len(d)
    if n == 0:
        return {"n": 0, "W+": 0, "z": 0.0, "p": 1.0, "r_rb": 0.0}
    order = sorted(range(n), key=lambda i: abs(d[i]))
    ranks = [0.0] * n
    i = 0
    ties = 0.0
    while i < n:
        j = i
        while j + 1 < n and abs(d[order[j + 1]]) == abs(d[order[i]]):
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = r
        t = j - i + 1
        ties += t**3 - t
        i = j + 1
    w_plus = sum(r for r, v in zip(ranks, d, strict=True) if v > 0)
    w_minus = sum(r for r, v in zip(ranks, d, strict=True) if v < 0)
    mean = n * (n + 1) / 4
    var = n * (n + 1) * (2 * n + 1) / 24 - ties / 48
    z = (w_plus - mean) / math.sqrt(var) if var > 0 else 0.0
    p = math.erfc(abs(z) / math.sqrt(2))
    return {"n": n, "W+": w_plus, "z": z, "p": p, "r_rb": (w_plus - w_minus) / (w_plus + w_minus)}


def mean_ci(xs: list[float]) -> tuple[float, float, float]:
    xs = [x for x in xs if x is not None]
    if not xs:
        return NAN3
    m = statistics.fmean(xs)
    if len(xs) < 2:
        return m, float("nan"), float("nan")
    se = statistics.stdev(xs) / math.sqrt(len(xs))
    t = T95.get(len(xs) - 1, 1.96)
    return m, m - t * se, m + t * se


T95 = {
    1: 12.71,
    2: 4.30,
    3: 3.18,
    4: 2.78,
    5: 2.57,
    6: 2.45,
    7: 2.36,
    8: 2.31,
    9: 2.26,
    10: 2.23,
    11: 2.20,
    12: 2.18,
    13: 2.16,
    14: 2.14,
    15: 2.13,
    16: 2.12,
    17: 2.11,
    18: 2.10,
    19: 2.09,
    20: 2.09,
    24: 2.06,
    29: 2.05,
}


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def fleiss_kappa(rows: list[list[str]]) -> float:
    cats = sorted({c for r in rows for c in r})
    n = len(rows[0]) if rows else 0
    if n < 2 or not rows:
        return float("nan")
    counts = [[r.count(c) for c in cats] for r in rows]
    p_i = [(sum(x * x for x in row) - n) / (n * (n - 1)) for row in counts]
    p_bar = statistics.fmean(p_i)
    p_j = [sum(row[j] for row in counts) / (len(rows) * n) for j in range(len(cats))]
    pe = sum(p * p for p in p_j)
    return 1.0 if pe == 1 else (p_bar - pe) / (1 - pe)


def pct(x: float) -> str:
    return "n/a" if x != x else f"{100 * x:.1f}%"


def fmt(x: float, d: int = 2) -> str:
    return "n/a" if x != x else f"{x:.{d}f}"


def pfmt(p: float) -> str:
    return "p < .001" if p < 0.001 else f"p = {p:.3f}".replace("0.", ".")


# ---------------------------------------------------------------- loading
def load_json_files(path: Path | None, schema_prefix: str) -> list[dict]:
    if not path:
        return []
    files = [path] if path.is_file() else sorted(path.glob("*.json"))
    out = []
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        for d in data if isinstance(data, list) else [data]:
            if str(d.get("schema", "")).startswith(schema_prefix):
                out.append(d)
    return out


# ---------------------------------------------------------------- Study 1
def study1(annotations: list[dict], lines: list[str], out_dir: Path) -> None:
    lines.append("## Study 1: human-validated hallucination rates\n")
    if not annotations:
        lines.append("No annotation files found.\n")
        return
    versions = {a["stimuli_version"] for a in annotations}
    annotators = sorted(a["annotator"] for a in annotations)
    # unit -> annotator -> label
    units: dict[tuple, dict[str, str]] = defaultdict(dict)
    omissions: dict[tuple, dict[str, str]] = defaultdict(dict)
    rows = []
    for a in annotations:
        for it in a["items"].values():
            if not it.get("labels"):
                continue
            omissions[(it["task_id"], it["system"])][a["annotator"]] = it.get("omission")
            for i, lab in enumerate(it["labels"]):
                unit = (it["task_id"], it["system"], i)
                units[unit][a["annotator"]] = lab["label"]
                rows.append(
                    {
                        "annotator": a["annotator"],
                        "task_id": it["task_id"],
                        "system": it["system"],
                        "claim": i,
                        "text": it["claims"][i]["text"],
                        "label": lab["label"],
                        "note": lab.get("note", ""),
                    }
                )
    with open(out_dir / "claims.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["annotator"])
        w.writeheader()
        w.writerows(rows)

    def consensus(labels: dict[str, str]) -> str | None:
        judged = [lab for lab in labels.values() if lab != "cannot_judge"]
        if not judged:
            return None
        return min(judged, key=SEVERITY.index)

    cons = {u: consensus(labs) for u, labs in units.items()}
    systems = sorted(
        {u[1] for u in units},
        key=lambda s: list(SYSTEM_NAMES).index(s) if s in SYSTEM_NAMES else 99,
    )
    lines.append(
        f"Annotators: {len(annotators)} ({', '.join(annotators)}). "
        f"Stimuli: {', '.join(sorted(versions))}. "
        "A claim is one sentence. When annotators disagree, the stricter label counts; "
        "'cannot judge' is left out.\n"
    )
    lines.append(
        "| System | Claims | Claim hallucination rate (95% CI) | Citation not in judgment "
        "| Wrong outcome | Answers with any error |"
    )
    lines.append("|---|---|---|---|---|---|")
    per_sys = {}
    for s in systems:
        us = [u for u in cons if u[1] == s and cons[u] is not None]
        n = len(us)
        k_err = sum(cons[u] in ERROR_LABELS for u in us)
        k_fab = sum(cons[u] == "fabricated_citation" for u in us)
        k_out = sum(cons[u] == "wrong_outcome" for u in us)
        tasks = sorted({u[0] for u in us})
        ans_err = {t: any(cons[u] in ERROR_LABELS for u in us if u[0] == t) for t in tasks}
        p, lo, hi = wilson(k_err, n)
        pa, _, _ = wilson(sum(ans_err.values()), len(tasks))
        per_sys[s] = {"units": us, "ans_err": ans_err}
        lines.append(
            f"| {SYSTEM_NAMES.get(s, s)} | {n} | {pct(p)} ({pct(lo)} to {pct(hi)}) "
            f"| {pct(k_fab / n if n else float('nan'))} | "
            f"{pct(k_out / n if n else float('nan'))} "
            f"| {pct(pa)} ({sum(ans_err.values())} of {len(tasks)}) |"
        )
    lines.append("")

    if "baseline" in per_sys:
        for s in [x for x in systems if x != "baseline"]:
            lines.append(f"**{SYSTEM_NAMES.get(s, s)} vs the free-text baseline.** ")
            red, lo, hi = relative_reduction(cons, "baseline", s)
            lines.append(
                f"Relative reduction in claim hallucination rate: {pct(red)} "
                f"(task-clustered bootstrap 95% CI {pct(lo)} to {pct(hi)})."
            )
            a, b = per_sys["baseline"]["ans_err"], per_sys[s]["ans_err"]
            both = sorted(set(a) & set(b))
            only_base = sum(a[t] and not b[t] for t in both)
            only_sys = sum(b[t] and not a[t] for t in both)
            p = binom_two_sided(min(only_base, only_sys), only_base + only_sys)
            lines.append(
                f"Paired answers: {only_base} answers wrong only in the baseline, "
                f"{only_sys} wrong only in this system "
                f"(exact McNemar {pfmt(p)}, n = {len(both)} questions).\n"
            )
        lines.append(
            "Target from the PRD (R35): at least a 50% reduction, and a 0% rate of citations "
            "not in the judgment for the guarded system. "
            "Report abstention accuracy and false refusals from the automatic evaluation "
            "next to these numbers [L24-1].\n"
        )

    lines.append("### Agreement between annotators\n")
    if len(annotators) < 2:
        lines.append(
            "Only one annotator: agreement cannot be computed. The protocol requires two or more.\n"
        )
        return
    shared = [u for u, labs in units.items() if all(a in labs for a in annotators)]
    for a1, a2 in combinations(annotators, 2):
        both = [u for u in units if a1 in units[u] and a2 in units[u]]
        la = [units[u][a1] for u in both]
        lb = [units[u][a2] for u in both]
        kb = cohen_kappa(
            ["error" if x in ERROR_LABELS else x for x in la],
            ["error" if x in ERROR_LABELS else x for x in lb],
        )
        lines.append(
            f"- {a1} and {a2}: Cohen's kappa {fmt(cohen_kappa(la, lb))} on all labels, "
            f"{fmt(kb)} on error vs correct ({len(both)} claims)."
        )
    if len(annotators) >= 3 and shared:
        matrix = [[units[u][a] for a in annotators] for u in shared]
        lines.append(
            f"- All annotators: Fleiss' kappa {fmt(fleiss_kappa(matrix))} ({len(shared)} claims)."
        )
    disagreements = [u for u in shared if len(set(units[u].values())) > 1]
    lines.append(
        f"\n{len(disagreements)} claims had disagreements; "
        "they are listed in claims.csv for adjudication.\n"
    )


def relative_reduction(
    cons: dict, base: str, sys_: str, reps: int = 2000
) -> tuple[float, float, float]:
    by_task = defaultdict(lambda: {base: [], sys_: []})
    for u, lab in cons.items():
        if lab is None or u[1] not in (base, sys_):
            continue
        by_task[u[0]][u[1]].append(lab in ERROR_LABELS)
    tasks = [t for t, v in by_task.items() if v[base] and v[sys_]]

    def rr(ts):
        b = [x for t in ts for x in by_task[t][base]]
        s = [x for t in ts for x in by_task[t][sys_]]
        rb = sum(b) / len(b) if b else float("nan")
        rs = sum(s) / len(s) if s else float("nan")
        return 1 - rs / rb if rb else float("nan")

    point = rr(tasks)
    rng = random.Random(20261201)
    boots = sorted(
        v for v in (rr([rng.choice(tasks) for _ in tasks]) for _ in range(reps)) if v == v
    )
    if not boots:
        return point, float("nan"), float("nan")
    return point, boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots)) - 1]


# ---------------------------------------------------------------- Study 2
def sus_score(items: list[int]) -> float:
    return 2.5 * sum((v - 1) if i % 2 == 0 else (5 - v) for i, v in enumerate(items))


def study2(sessions: list[dict], stimuli: dict | None, lines: list[str], out_dir: Path) -> None:
    lines.append("## Study 2: usability and reliance\n")
    done = [s for s in sessions if s.get("finished_at")]
    if not done:
        lines.append("No finished session files found.\n")
        return
    lines.append(
        f"Participants: {len(done)} finished sessions "
        f"({len(sessions) - len(done)} unfinished, excluded). "
        f"Roles: {dict(Counter((s.get('about') or {}).get('role', 'unknown') for s in done))}. "
        f"Orders: {dict(Counter(s['order_index'] + 1 for s in done))}.\n"
    )
    task_rows = []
    per = defaultdict(dict)  # pid -> cond -> metrics
    for s in done:
        for pos, b in enumerate(s["blocks"]):
            c = b["condition"]
            ts = b["tasks"]
            ai_wrong = [t for t in ts if t["ai_implied"] != t["correct_choice"]]
            ai_right = [t for t in ts if t["ai_implied"] == t["correct_choice"]]
            q = b.get("questionnaire") or {}
            per[s["participant"]][c] = {
                "position": pos,
                "accuracy": statistics.fmean(t["correct"] for t in ts) if ts else None,
                "over_reliance": statistics.fmean(t["choice"] == t["ai_implied"] for t in ai_wrong)
                if ai_wrong
                else None,
                "override_correct": statistics.fmean(t["correct"] for t in ai_wrong)
                if ai_wrong
                else None,
                "accept_when_right": statistics.fmean(t["correct"] for t in ai_right)
                if ai_right
                else None,
                "confidence": statistics.fmean(t["confidence"] for t in ts) if ts else None,
                "time_s": statistics.median(t["ms_total"] / 1000 for t in ts) if ts else None,
                "source_s": statistics.fmean(t["ms_source_open"] / 1000 for t in ts)
                if ts
                else None,
                "checked_share": statistics.fmean((t["n_source_open"] > 0) for t in ts)
                if ts
                else None,
                "sus": sus_score(q["sus"]) if q.get("sus") else None,
                "trust": statistics.fmean(q["trust"]) if q.get("trust") else None,
                "effort": q.get("effort"),
            }
            for t in ts:
                task_rows.append(
                    {
                        "participant": s["participant"],
                        "order_index": s["order_index"],
                        "block": pos + 1,
                        "condition": c,
                        "set": b["set"],
                        "task_id": t["task_id"],
                        "choice": t["choice"],
                        "correct_choice": t["correct_choice"],
                        "ai_implied": t["ai_implied"],
                        "ai_wrong": int(t["ai_implied"] != t["correct_choice"]),
                        "correct": int(t["correct"]),
                        "agreed_with_ai": int(t["agreed_with_ai"]),
                        "confidence": t["confidence"],
                        "ms_total": t["ms_total"],
                        "ms_after_answer": t.get("ms_after_answer"),
                        "ms_source_open": t["ms_source_open"],
                        "n_source_open": t["n_source_open"],
                        "n_cite_open": t["n_cite_open"],
                        "n_cite_preview": t["n_cite_preview"],
                        "n_find": t["n_find"],
                    }
                )
    with open(out_dir / "tasks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(task_rows[0].keys()))
        w.writeheader()
        w.writerows(task_rows)

    conds = [c for c in ["baseline", "grounded", "verify"] if any(c in v for v in per.values())]
    metrics = [
        ("accuracy", "Task accuracy", True),
        ("over_reliance", "Over-reliance: chose the AI's wrong answer", True),
        ("override_correct", "Correct when the AI was wrong", True),
        ("accept_when_right", "Correct when the AI was right", True),
        ("confidence", "Confidence (1 to 5)", False),
        ("time_s", "Median time per question (s)", False),
        ("source_s", "Time with the judgment open (s per question)", False),
        ("checked_share", "Questions where the judgment was opened", True),
        ("sus", "SUS (0 to 100)", False),
        ("trust", "Trust (1 to 7)", False),
        ("effort", "Mental effort (1 to 9)", False),
    ]
    lines.append(
        "| Measure | "
        + " | ".join(f"{CONDITION_NAMES.get(c, c)}: mean (95% CI)" for c in conds)
        + " | Paired test |"
    )
    lines.append("|---|" + "---|" * (len(conds) + 1))
    for key, label, is_pct in metrics:
        cells = []
        for c in conds:
            m, lo, hi = mean_ci([v[c][key] for v in per.values() if c in v])
            if is_pct and lo == lo:
                lo, hi = max(0.0, lo), min(1.0, hi)
            cells.append(
                f"{pct(m)} ({pct(lo)} to {pct(hi)})"
                if is_pct
                else f"{fmt(m, 1)} ({fmt(lo, 1)} to {fmt(hi, 1)})"
            )
        test = ""
        if len(conds) >= 2:
            a, b = conds[1], conds[0]
            pairs = [
                (v[a][key], v[b][key])
                for v in per.values()
                if a in v and b in v and v[a][key] is not None and v[b][key] is not None
            ]
            if pairs:
                r = wilcoxon([x for x, _ in pairs], [y for _, y in pairs])
                test = (
                    f"Wilcoxon z = {fmt(r['z'])}, {pfmt(r['p'])}, "
                    f"r = {fmt(r['r_rb'])} (n = {r['n']})"
                )
        lines.append(f"| {label} | " + " | ".join(cells) + f" | {test} |")
    lines.append(
        f"\nPaired tests compare {CONDITION_NAMES.get(conds[-1], '')} "
        f"with {CONDITION_NAMES.get(conds[0], '')}; "
        "r is the matched-pairs rank-biserial correlation "
        "(positive = higher in the second condition). "
        "With several measures, treat only the pre-registered primary outcomes "
        "as confirmatory (protocol §5.6).\n"
    )

    lines.append("### Usability criterion\n")
    for c in conds:
        sus = [v[c]["sus"] for v in per.values() if c in v and v[c]["sus"] is not None]
        if sus:
            m, lo, hi = mean_ci(sus)
            above = sum(x >= SUS_BENCHMARK for x in sus)
            lines.append(
                f"- {CONDITION_NAMES.get(c, c)}: mean SUS {fmt(m, 1)} "
                f"(95% CI {fmt(lo, 1)} to {fmt(hi, 1)}); "
                f"{above} of {len(sus)} participants at or above {SUS_BENCHMARK:.0f}."
            )
    lines.append(
        "\nThe protocol counts usability feedback as positive when the grounded tool's "
        "mean SUS is at least 68 and the "
        "lower CI bound is above 50, supported by the themes from think-aloud and interviews.\n"
    )

    pref = Counter()
    for s in done:
        p = (s.get("final") or {}).get("preference")
        cond = next((b["condition"] for b in s["blocks"] if b["label"] == p), "none")
        pref[CONDITION_NAMES.get(cond, "No preference")] += 1
    lines.append("### Preference\n")
    lines.append(", ".join(f"{k}: {v}" for k, v in pref.most_common()) + "\n")

    lines.append("### Order check\n")
    for c in conds:
        firsts = [v[c]["accuracy"] for v in per.values() if c in v and v[c]["position"] == 0]
        seconds = [v[c]["accuracy"] for v in per.values() if c in v and v[c]["position"] == 1]
        lines.append(
            f"- {CONDITION_NAMES.get(c, c)}: accuracy "
            f"{pct(statistics.fmean(firsts)) if firsts else 'n/a'} when used first, "
            f"{pct(statistics.fmean(seconds)) if seconds else 'n/a'} when used second."
        )
    lines.append("")
    open_text = [
        (s["participant"], k, (s.get("final") or {}).get(k, ""))
        for s in done
        for k in ("why", "how_checked", "confusing")
    ]
    open_text = [x for x in open_text if x[2].strip()]
    with open(out_dir / "open_text.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["participant", "question", "answer"])
        w.writerows(open_text)
    lines.append(
        f"{len(open_text)} open-text answers written to open_text.csv "
        "for thematic analysis (protocol §5.7).\n"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--annotations", type=Path, help="folder (or file) of annotations-*.json")
    ap.add_argument("--sessions", type=Path, help="folder (or file) of session-*.json")
    ap.add_argument("--stimuli", type=Path, help="the stimuli file used (for labels)")
    ap.add_argument("--out", type=Path, default=Path("results/report.md"))
    args = ap.parse_args()
    if not args.annotations and not args.sessions:
        ap.error("give --annotations and/or --sessions")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    stimuli = json.loads(args.stimuli.read_text(encoding="utf-8")) if args.stimuli else None
    lines = ["# Judgment Reader: study results\n"]
    if stimuli and "HAND-AUTHORED" in stimuli.get("note", ""):
        lines.append(
            "> **Pilot stimuli.** These answers were hand-authored for piloting. "
            "Do not report these numbers as results.\n"
        )
    study1(load_json_files(args.annotations, "judgment-reader-annotation"), lines, args.out.parent)
    study2(
        load_json_files(args.sessions, "judgment-reader-study-session"),
        stimuli,
        lines,
        args.out.parent,
    )
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
