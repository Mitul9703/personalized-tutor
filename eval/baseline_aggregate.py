"""Aggregate baseline_eval into the final multi-baseline comparison tables.

Reads data/runs/<EVAL_RUN_ID>/results.json and writes report.md. Reports, per
system, mean +/- spread of the Milestone-2 metrics, overall and per dataset,
plus completion counts and sample sizes.
"""
import json
import os
from pathlib import Path
from statistics import mean, pstdev

HERE = Path(__file__).resolve().parent
RUN_ID = os.environ.get("EVAL_RUN_ID", "baselines_final")
OUT = HERE / "data" / "runs" / RUN_ID
LABELS = {"system": "Personalized Tutor", "single_call": "Single-call (B1)", "rag": "Fixed RAG (B2)"}


def cells(recs, system, dataset=None):
    out = []
    for r in recs:
        if dataset and r["dataset"] != dataset:
            continue
        out += [c for c in r.get("cells", []) if c["system"] == system]
    return out


def ms(vals, pct=False):
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return "N/A"
    m, s = mean(vals), (pstdev(vals) if len(vals) > 1 else 0.0)
    return f"{m*100:.0f}% ± {s*100:.0f}" if pct else f"{m:.2f} ± {s:.2f}"


def metric(cs, name, pct=False):
    return ms([c.get("metrics", {}).get(name) for c in cs], pct=pct)


def completion(cs):
    done = sum(bool(c.get("completed")) for c in cs)
    return f"{done}/{len(cs)}"


def table(recs, dataset=None):
    L = ["| System | Answerability | Quality /5 | Groundedness | Citation validity | Completion | Latency, s |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for sysk, label in LABELS.items():
        cs = cells(recs, sysk, dataset)
        if not cs:
            continue
        L.append(f"| {label} | {metric(cs,'answerability',pct=True)} | {metric(cs,'quality')} | "
                 f"{metric(cs,'grounding',pct=True)} | {metric(cs,'citation_validity',pct=True)} | "
                 f"{completion(cs)} | {ms([c.get('latency') for c in cs])} |")
    return L


def main():
    data = json.loads((OUT / "results.json").read_text())
    recs = data["results"]
    runs = data.get("runs")
    datasets = data.get("datasets", sorted({r["dataset"] for r in recs}))
    topics = len(recs)
    total_cells = sum(len(r.get("cells", [])) for r in recs)
    L = ["# Final Evaluation: Proposed System vs Baselines", "",
         f"**Run:** `{RUN_ID}`  |  **Datasets:** {len(datasets)} ({', '.join(datasets)})  |  "
         f"**Topics:** {topics}  |  **Runs/topic:** {runs}  |  **Generations scored:** {total_cells}", "",
         "All systems run on the same base model (gpt-6-luna) and are scored by the same judge, so "
         "differences reflect the workflow, not the model. Questions are frozen and withheld from the "
         "generators. Answerability = answer 5 fixed questions using only the lesson (1/0.5/0 vs reference); "
         "Quality = judge mean of alignment/appropriateness/accuracy; Groundedness = source-labelled slides "
         "supported by the source; Citation validity = citations resolving to real source text.", "",
         "## Overall (both datasets)", ""]
    L += table(recs)
    for ds in datasets:
        L += ["", f"## Dataset: {ds}", ""]
        L += table(recs, ds)
    # dataset sizes
    L += ["", "## Datasets and sample counts", "",
          "| Dataset | Topics | Runs/topic | Generations/system |",
          "|---|---:|---:|---:|"]
    for ds in datasets:
        dtopics = [r for r in recs if r["dataset"] == ds]
        per_sys = sum(len([c for c in r.get("cells", []) if c["system"] == "system"]) for r in dtopics)
        L.append(f"| {ds} | {len(dtopics)} | {runs} | {per_sys} |")
    errs = [(r['dataset'], r['topic_key'], e) for r in recs for e in r.get('errors', [])]
    if errs:
        L += ["", "## Errors", ""] + [f"- `{d}/{k}`: {e}" for d, k, e in errs]
    (OUT / "report.md").write_text("\n".join(L), encoding="utf-8")
    print("wrote", OUT / "report.md")


if __name__ == "__main__":
    main()
