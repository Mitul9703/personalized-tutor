"""Final multi-baseline evaluation (Milestone-2 metrics, fair same-model comparison).

Compares the proposed system against content-generation baselines on two datasets:

  Systems : Personalized Tutor (proposed) | Single-call (B1) | Fixed RAG (B2)
  Datasets: ML (gradient descent, overfitting, backpropagation)
            College / d2l (Adam, momentum, RMSProp)
  Metrics : answerability, quality (1-5), groundedness, citation validity,
            completion, latency  -- the Milestone-2 set, applied identically.

All systems run on the same base model (gpt-6-luna) and are scored by the same
judge, so differences are attributable to the workflow, not the model. Instructional
Agents is added as a third baseline separately (its decks are scored with the same
judge in eval/ia_comparison).

Run from backend/ with DATABASE_URL set to the tutor_eval database and the API up.
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, pstdev

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

import questions as Q
from questions import ask_json, make_questions, validate_questions
from learner import answer_from_tutorial, score_answers, _deck_text
from judge import judge_deck, score_judgment, citation_stats
from baselines import REQUEST, chunk_view, single_call_baseline, rag_baseline, require_deck
import personalization as pz

Q.CALLS = None

BASE = os.environ.get("TUTOR_API", "http://127.0.0.1:8000").rstrip("/")
RUN_ID = os.environ.get("EVAL_RUN_ID", "baselines_final")
OUT = HERE / "data" / "runs" / RUN_ID
RUNS = int(os.environ.get("EVAL_RUNS", "3"))
CONCURRENCY = int(os.environ.get("EVAL_CONCURRENCY", "6"))
QN = int(os.environ.get("EVAL_QUESTIONS", "5"))

DATASETS = {
    "ml": [
        {"key": "gradient_descent", "doc": "ml/gradient_descent.txt",
         "topic": "how gradient descent minimizes a loss function"},
        {"key": "overfitting", "doc": "ml/overfitting.txt",
         "topic": "what overfitting is and how to reduce it"},
        {"key": "backpropagation", "doc": "ml/backpropagation.txt",
         "topic": "how backpropagation computes gradients"},
    ],
    "college": [
        {"key": "adam", "doc": "college/d2l_optimization.txt",
         "topic": "the Adam optimizer and how it combines momentum and RMSProp"},
        {"key": "momentum", "doc": "college/d2l_optimization.txt",
         "topic": "momentum and how a leaky average of past gradients smooths and speeds up updates"},
        {"key": "rmsprop", "doc": "college/d2l_optimization.txt",
         "topic": "RMSProp and how it adapts the step size per coordinate using a moving average of squared gradients"},
    ],
}
SYSTEMS = ["system", "single_call", "rag"]
MAX_SOURCE = 50000

_print_lock = threading.Lock()


def log(*a):
    with _print_lock:
        print(f"[{datetime.now().strftime('%H:%M:%S')}]", *a, flush=True)


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def excerpt(text, maximum=MAX_SOURCE):
    if len(text) <= maximum:
        return text.strip()
    cut = text.rfind("\n\n", 0, maximum)
    return text[:cut if cut > 200 else maximum].strip()


def _request(method, path, body=None, upload=None, retries=3):
    headers, payload = {}, None
    if upload is not None:
        b = "----tutoreval"
        payload = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{Path(upload).name}"\r\n'
                   'Content-Type: text/plain\r\n\r\n').encode() + Path(upload).read_bytes() + f"\r\n--{b}--\r\n".encode()
        headers["content-type"] = f"multipart/form-data; boundary={b}"
    elif body is not None:
        payload, headers = json.dumps(body).encode(), {"content-type": "application/json"}
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(BASE + path, data=payload, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=900) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            last = RuntimeError(f"HTTP {e.code}: {method} {path}: {e.read().decode(errors='replace')[:200]}")
            if e.code < 500:
                raise last
        except (urllib.error.URLError, TimeoutError) as e:
            last = RuntimeError(f"{type(e).__name__}: {method} {path}")
        time.sleep(2 * (attempt + 1))
    raise last


def setup_course(doc_path, topic):
    cid = _request("POST", "/courses", {"title": "Final: " + Path(doc_path).stem})["course_id"]
    saved = _request("POST", f"/courses/{cid}/onboarding", pz.NOVICE)
    if saved.get("profile") != pz.NOVICE:
        raise RuntimeError("onboarding mismatch")
    up = _request("POST", f"/courses/{cid}/documents", upload=doc_path)
    if up.get("status") != "ready" or up.get("chunks", 0) <= 0:
        raise RuntimeError(f"upload not ready: {up}")
    _request("POST", f"/courses/{cid}/survey", {})
    from app.store.db import SessionLocal
    from app.store.models import Chunk
    with SessionLocal() as s:
        rows = s.query(Chunk).filter_by(course_id=cid).order_by(Chunk.ordinal).all()
        chunks = chunk_view(rows, Path(doc_path).name)
    return cid, chunks


def resolve_citation(chunk_id, source):
    try:
        r = _request("GET", f"/chunks/{chunk_id}", retries=1)
    except RuntimeError:
        return False
    t = r.get("text")
    return isinstance(t, str) and bool(t) and t in source


def generate(system, cid, topic, source, chunks, docname):
    start = time.monotonic()
    if system == "system":
        raw = _request("POST", f"/courses/{cid}/messages", {"text": lesson_request(topic)})
        deck = raw.get("deck")
    elif system == "single_call":
        deck = single_call_baseline(source, topic, chunks=chunks, profile=pz.NOVICE)
    else:
        from app.store.db import SessionLocal
        with SessionLocal() as s:
            deck = rag_baseline(source, topic, session=s, course_id=cid, filename=docname, profile=pz.NOVICE)
    secs = time.monotonic() - start
    try:
        require_deck(deck)
    except (ValueError, TypeError):
        deck = None
    return deck, secs


def lesson_request(topic):
    return (f"Create five concise slides teaching {topic}. Include headings, bullets, and optional "
            "explanatory notes. Adapt to my saved learner profile. Cite uploaded material and label "
            "additional knowledge as supplementary.")


def score_deck(deck, source, topic, questions):
    m = {}
    try:
        graded = score_answers(questions, answer_from_tutorial(deck, questions))
        m["answerability"] = graded["score"]
    except Exception as e:
        m["answerability"] = None
        m["answerability_error"] = str(e)[:150]
    try:
        sj = score_judgment(deck, judge_deck(deck, source, topic, pz.NOVICE))
        m["quality"] = sj.get("quality")
        m["grounding"] = sj.get("grounded")
    except Exception as e:
        m["quality"] = m["grounding"] = None
        m["judge_error"] = str(e)[:150]
    try:
        cs = citation_stats(deck, lambda c: resolve_citation(c, source))
        m["citation_validity"] = cs.get("citation_validity")
    except Exception as e:
        m["citation_validity"] = None
    m["slides"] = len(deck["slides"])
    m["words"] = len(_deck_text(deck).split())
    return m


def run_topic(dataset, task):
    key, topic = task["key"], task["topic"]
    doc_path = str(HERE / "data" / task["doc"])
    source = excerpt(Path(doc_path).read_text(encoding="utf-8", errors="ignore"))
    tag = f"{dataset}/{key}"
    rec = {"dataset": dataset, "topic_key": key, "topic": topic, "started_at": now(),
           "cells": [], "errors": []}
    try:
        log(tag, "authoring questions")
        qs = make_questions(source, topic, QN)
        try:
            validate_questions(source, qs)
        except ValueError:
            qs2 = make_questions(source, topic, QN)
            try:
                validate_questions(source, qs2); qs = qs2
            except ValueError:
                pass
        rec["questions"] = qs
        log(tag, "setup course")
        cid, chunks = setup_course(doc_path, topic)
        docname = Path(doc_path).name
        for run_idx in range(1, RUNS + 1):
            for system in SYSTEMS:
                deck, secs = generate(system, cid, topic, source, chunks, docname)
                cell = {"system": system, "run": run_idx, "latency": secs,
                        "completed": deck is not None}
                if deck is not None:
                    cell["metrics"] = score_deck(deck, source, topic, qs)
                else:
                    cell["metrics"] = {"answerability": 0.0, "quality": None, "grounding": None,
                                       "citation_validity": None}
                rec["cells"].append(cell)
                log(tag, f"run{run_idx} {system}: completed={cell['completed']} "
                         f"ans={cell['metrics'].get('answerability')}")
                save(OUT / "runs" / f"{dataset}_{key}.json", rec)
    except Exception as e:
        rec["errors"].append(f"{type(e).__name__}: {e}")
    rec["finished_at"] = now()
    save(OUT / "runs" / f"{dataset}_{key}.json", rec)
    log(tag, "done errors=" + str(len(rec["errors"])))
    return rec


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if _request("GET", "/health").get("status") != "ok":
        raise SystemExit("API unhealthy")
    jobs = [(ds, t) for ds, tasks in DATASETS.items() for t in tasks]
    log(f"run_id={RUN_ID} datasets={list(DATASETS)} topics={len(jobs)} runs={RUNS} "
        f"systems={SYSTEMS} concurrency={CONCURRENCY}")
    results = []
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        futs = {pool.submit(run_topic, ds, t): (ds, t["key"]) for ds, t in jobs}
        for fut in as_completed(futs):
            results.append(fut.result())
            save(OUT / "results.json", {"run_id": RUN_ID, "runs": RUNS, "systems": SYSTEMS,
                                        "datasets": list(DATASETS), "results": results, "updated_at": now()})
    save(OUT / "results.json", {"run_id": RUN_ID, "runs": RUNS, "systems": SYSTEMS,
                                "datasets": list(DATASETS), "results": results, "finished_at": now()})
    log("all done:", len(results), "topics")


if __name__ == "__main__":
    main()
