"""Aggregate adaptive_eval run records into a stakeholder-facing report.

Reads data/runs/<EVAL_RUN_ID>/results.json and writes report.md next to it.
Reports mean +/- spread across runs, per topic and overall, and is explicit
about small-n: the headline is the memory ablation (gain on originally-missed
questions, memory-on vs memory-off), the rest is self-evaluation.
"""
import json
import os
from pathlib import Path
from statistics import mean, pstdev

HERE = Path(__file__).resolve().parent
RUN_ID = os.environ.get("EVAL_RUN_ID", "adaptive")
OUT = HERE / "data" / "runs" / RUN_ID


def nums(rows, path):
    out = []
    for r in rows:
        v = r
        for k in path:
            v = v.get(k) if isinstance(v, dict) else None
        if isinstance(v, (int, float)):
            out.append(float(v))
    return out


def ms(values, pct=False):
    if not values:
        return "N/A"
    m = mean(values)
    s = pstdev(values) if len(values) > 1 else 0.0
    if pct:
        return f"{m*100:.0f}% ± {s*100:.0f} (n={len(values)})"
    return f"{m:.2f} ± {s:.2f} (n={len(values)})"


def frac(rows, path):
    vals = [bool(_dig(r, path)) for r in rows if _dig(r, path) is not None]
    return f"{sum(vals)}/{len(vals)}" if vals else "N/A"


def _dig(r, path):
    v = r
    for k in path:
        v = v.get(k) if isinstance(v, dict) else None
    return v


def main():
    data = json.loads((OUT / "results.json").read_text())
    rows = data["results"]
    topics = data.get("topics", sorted({r["topic_key"] for r in rows}))
    L = []
    L += ["# Adaptive-Tutoring Evaluation", "",
          f"**Run:** `{RUN_ID}`  |  **Topics:** {len(topics)} (fictional)  |  "
          f"**Runs/topic:** {data.get('runs')}  |  **Total run records:** {len(rows)}", "",
          "All topics are invented, so the simulated learner cannot answer from prior knowledge: "
          "any score reflects what the lesson taught, not what the model already knew.", ""]

    # ---------- headline: memory ablation ----------
    L += ["## 1. Memory ablation (the one comparison)", "",
          "A learner takes a lesson, is quizzed, and asks for a follow-up. In **memory-on** the quiz "
          "mistakes are recorded in the learner model and the follow-up is generated with that memory; "
          "in **memory-off** the follow-up is generated in a fresh course with no recorded mistakes. The "
          "follow-up request text is identical. We score each follow-up **only on the questions the "
          "learner originally missed**.", "",
          "| Topic | n | Missed/first lesson | Gain on missed (memory-on) | Gain on missed (memory-off) | Memory benefit (on−off) |",
          "|---|---:|---:|---:|---:|---:|"]
    for t in topics:
        tr = [r for r in rows if r["topic_key"] == t]
        L.append(f"| {t} | {len(tr)} | {ms(nums(tr, ['ablation','missed_count']))} | "
                 f"{ms(nums(tr, ['ablation','gain_on_missed']))} | {ms(nums(tr, ['ablation','gain_off_missed']))} | "
                 f"{ms(nums(tr, ['ablation','memory_benefit']))} |")
    L.append(f"| **ALL** | {len(rows)} | {ms(nums(rows, ['ablation','missed_count']))} | "
             f"{ms(nums(rows, ['ablation','gain_on_missed']))} | {ms(nums(rows, ['ablation','gain_off_missed']))} | "
             f"**{ms(nums(rows, ['ablation','memory_benefit']))}** |")
    benefits = nums(rows, ["ablation", "memory_benefit"])
    wins = sum(b > 0 for b in benefits)
    L += ["", f"**Memory helped (on > off) in {wins}/{len(benefits)} runs where both arms produced a valid follow-up.** "
          "Gain is in points on a 0–1 scale (1 = full credit) averaged over the missed questions. "
          "A positive memory benefit means remembering the learner's mistakes produced a follow-up that "
          "re-taught the weak spots better than a memoryless follow-up.", ""]

    # ---------- personalization ----------
    L += ["## 2. Personalisation (self-evaluation)", "",
          "Novice vs advanced lesson on the same topic. **Differentiation** is a judge's 1–5 rating of "
          "appropriate adaptation (depth, prerequisites, terminology — not length). **Blind ID** shows a "
          "judge both lessons unlabeled and asks which is the beginner's.", "",
          "| Topic | Differentiation /5 | Direction correct | Blind ID correct |",
          "|---|---:|---:|---:|"]
    for t in topics:
        tr = [r for r in rows if r["topic_key"] == t]
        L.append(f"| {t} | {ms(nums(tr, ['personalization','differ']))} | "
                 f"{frac(tr, ['personalization','direction_correct'])} | {frac(tr, ['personalization','blind','correct'])} |")
    L.append(f"| **ALL** | {ms(nums(rows, ['personalization','differ']))} | "
             f"{frac(rows, ['personalization','direction_correct'])} | {frac(rows, ['personalization','blind','correct'])} |")

    # ---------- faithfulness ----------
    L += ["", "## 3. Faithfulness (self-evaluation)", "",
          "On the initial lesson: **grounding** = source-labelled slides supported by the source; "
          "**citation validity** = citations resolving to real source text; **quality** = judge mean of "
          "alignment/appropriateness/accuracy (1–5).", "",
          "| Topic | Grounding | Citation validity | Quality /5 |",
          "|---|---:|---:|---:|"]
    for t in topics:
        tr = [r for r in rows if r["topic_key"] == t]
        L.append(f"| {t} | {ms(nums(tr, ['faithfulness','grounding']), pct=True)} | "
                 f"{ms(nums(tr, ['faithfulness','citation_validity']), pct=True)} | {ms(nums(tr, ['faithfulness','quality']))} |")
    L.append(f"| **ALL** | {ms(nums(rows, ['faithfulness','grounding']), pct=True)} | "
             f"{ms(nums(rows, ['faithfulness','citation_validity']), pct=True)} | {ms(nums(rows, ['faithfulness','quality']))} |")

    # ---------- reliability ----------
    init_ok = [r for r in rows if _dig(r, ['reliability','initial_completed'])]
    lat = nums(rows, ['reliability','initial_latency'])
    L += ["", "## 4. Reliability (self-evaluation)", "",
          f"- **Completion (initial lesson):** {len(init_ok)}/{len(rows)} runs produced a valid deck.",
          f"- **Initial-lesson latency:** {ms(lat)} seconds.",
          f"- **Total errors logged across all runs:** {sum(len(r.get('errors', [])) for r in rows)}.", ""]

    # ---------- errors appendix ----------
    errs = [(r['topic_key'], r['run'], e) for r in rows for e in r.get('errors', [])]
    if errs:
        L += ["## Errors / failures (shown, not hidden)", ""]
        for k, run, e in errs:
            L.append(f"- `{k}#{run}`: {e}")
        L.append("")

    L += ["## How to read this", "",
          "- n is small by design (a pilot). The ablation is the claim that matters; the rest describes the system.",
          "- The memory benefit isolates exactly our contribution: same pipeline, same request, the only",
          "  difference is whether the learner's recorded mistakes were in context.",
          "- Fictional topics mean the no-lesson baseline is near zero, so these are teaching effects, not priors.", ""]

    (OUT / "report.md").write_text("\n".join(L), encoding="utf-8")
    print("wrote", OUT / "report.md")


if __name__ == "__main__":
    main()
