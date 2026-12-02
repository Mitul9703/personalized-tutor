"""Parse Instructional Agents LaTeX slide output into a deck and score it with the
SAME judge and SAME frozen questions used for the proposed system and baselines,
so IA is a fair third baseline on identical metrics.

Reads IA runs from ia_baseline/exp/foc_<key>/ and the frozen questions/source from
the baselines_final run records. Writes eval/data/runs/<EVAL_RUN_ID>/ia_results.json.
"""
import glob
import json
import os
import re
import sys
from pathlib import Path
from statistics import mean, pstdev

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

import questions as Q
from learner import answer_from_tutorial, score_answers
from judge import judge_deck, score_judgment
import personalization as pz
from baselines import require_deck

Q.CALLS = None

IA_EXP = HERE.parent.parent / "ia_baseline" / "exp"
BASE_RUN = HERE / "data" / "runs" / "baselines_final" / "runs"
OUT = HERE / "data" / "runs" / os.environ.get("EVAL_RUN_ID", "baselines_final")
MAX_SOURCE = 50000

# IA topic key -> (dataset, doc relative path) matching the baseline run records
TOPICS = {
    "gradient_descent": ("ml", "ml/gradient_descent.txt"),
    "overfitting": ("ml", "ml/overfitting.txt"),
    "backpropagation": ("ml", "ml/backpropagation.txt"),
    "adam": ("college", "college/d2l_optimization.txt"),
    "momentum": ("college", "college/d2l_optimization.txt"),
    "rmsprop": ("college", "college/d2l_optimization.txt"),
}


def clean(s):
    s = re.sub(r"\\(textbf|emph|textit|texttt|underline)\{(.+?)\}", r"\2", s, flags=re.DOTALL)
    s = re.sub(r"\\item", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^{}]*\})?", " ", s)  # strip remaining commands
    s = re.sub(r"[{}$\\&]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_frames(exp_dir):
    frames = []
    for tex_file in sorted(glob.glob(str(Path(exp_dir) / "chapter_*" / "slides.tex"))):
        src = Path(tex_file).read_text(encoding="utf-8", errors="ignore")
        frames += re.findall(r"\\begin\{frame\}.*?\\end\{frame\}", src, re.DOTALL)
    return frames


def frame_to_slide(tex, idx):
    mt = re.search(r"\\frametitle\{(.+?)\}", tex, re.DOTALL)
    heading = clean(mt.group(1)) if mt else ""
    bullets = []
    # list items
    for b in re.findall(r"\\item\s+(.+?)(?=\\item|\\end\{enumerate\}|\\end\{itemize\})", tex, re.DOTALL):
        c = clean(b)
        if len(c) > 1:
            bullets.append(c)
    # block{title}{body} definitions -> bullet "title: body"
    for btitle, bbody in re.findall(r"\\begin\{block\}\{(.+?)\}(.+?)\\end\{block\}", tex, re.DOTALL):
        c = clean(bbody)
        if len(c) > 1:
            bullets.append(f"{clean(btitle)}: {c}" if clean(btitle) else c)
    # speaker note -> notes field (counts toward answerability like our decks' notes)
    mn = re.search(r"\\note\{(.+?)\}\s*\\end\{frame\}", tex, re.DOTALL)
    notes = clean(mn.group(1)) if mn else None
    if not heading:
        heading = bullets[0][:60] if bullets else f"Slide {idx}"
    slide = {"id": f"s{idx}", "heading": heading, "bullets": bullets or [heading],
             "provenance": "source", "citations": []}
    if notes:
        slide["notes"] = notes
    return slide


def build_deck(exp_dir, title):
    slides = []
    for i, tex in enumerate(parse_frames(exp_dir), 1):
        s = frame_to_slide(tex, i)
        # skip pure title/section frames with trivial content
        if s["bullets"] and not (len(s["bullets"]) == 1 and len(s["bullets"][0]) < 3):
            slides.append(s)
    # renumber ids
    for i, s in enumerate(slides, 1):
        s["id"] = f"s{i}"
    return {"title": title, "slides": slides}


def excerpt(text, maximum=MAX_SOURCE):
    if len(text) <= maximum:
        return text.strip()
    cut = text.rfind("\n\n", 0, maximum)
    return text[:cut if cut > 200 else maximum].strip()


def score_one(key):
    dataset, doc = TOPICS[key]
    exp_dir = IA_EXP / f"foc_{key}"
    if not exp_dir.exists():
        return {"key": key, "status": "no_ia_run"}
    base = json.load(open(BASE_RUN / f"{dataset}_{key}.json"))
    questions = base["questions"]
    topic = base["topic"]
    source = excerpt((HERE / "data" / doc).read_text(encoding="utf-8", errors="ignore"))
    deck = build_deck(exp_dir, f"Instructional Agents: {key}")
    rec = {"key": key, "dataset": dataset, "topic": topic, "ia_slides": len(deck["slides"])}
    try:
        require_deck(deck)
    except (ValueError, TypeError) as e:
        return {**rec, "status": "invalid_deck", "error": str(e)[:150]}
    try:
        rec["answerability"] = score_answers(questions, answer_from_tutorial(deck, questions))["score"]
    except Exception as e:
        rec["answerability"] = None; rec["ans_err"] = str(e)[:120]
    try:
        sj = score_judgment(deck, judge_deck(deck, source, topic, pz.NOVICE))
        rec["quality"] = sj.get("quality")
        rec["grounding"] = sj.get("grounded")
    except Exception as e:
        rec["quality"] = rec["grounding"] = None; rec["judge_err"] = str(e)[:120]
    rec["status"] = "ok"
    return rec


def main():
    keys = sys.argv[1:] or list(TOPICS)
    results = [score_one(k) for k in keys]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ia_results.json").write_text(json.dumps(results, indent=2) + "\n")
    ok = [r for r in results if r.get("status") == "ok"]
    def agg(name):
        vals = [r[name] for r in ok if isinstance(r.get(name), (int, float))]
        return f"{mean(vals):.2f} \u00b1 {pstdev(vals) if len(vals)>1 else 0:.2f} (n={len(vals)})" if vals else "N/A"
    print("IA scored:", len(ok), "of", len(keys))
    for r in results:
        print(" ", r["key"], r.get("status"), "slides=" + str(r.get("ia_slides")),
              "ans=" + str(r.get("answerability")), "qual=" + str(r.get("quality")),
              "ground=" + str(r.get("grounding")))
    print("IA MEANS -> answerability:", agg("answerability"), "| quality:", agg("quality"), "| grounding:", agg("grounding"))


if __name__ == "__main__":
    main()
