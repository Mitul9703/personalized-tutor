"""Adaptive-tutoring evaluation on fictional topics.

What this measures, and why it is built this way:

  * The one comparison is an ABLATION of our own system, not a race against a
    different system. A learner takes a lesson, is quizzed, and asks for a
    follow-up lesson. In the MEMORY-ON arm the quiz mistakes are recorded in the
    learner model (the real product loop: quiz -> submit -> record_misconceptions),
    so the follow-up is generated with that memory in context. In the MEMORY-OFF
    arm the follow-up is generated in a fresh course with no recorded mistakes.
    The follow-up REQUEST text is identical in both arms, so the only thing that
    differs is whether the system remembers what the learner got wrong.

  * We score the follow-up on the questions the learner ORIGINALLY MISSED. If
    memory helps, the memory-on follow-up re-teaches those weak spots and the
    score on them rises more than the memory-off follow-up. This neutralises the
    "the model already knew 80%" problem: we only look at items the learner got
    wrong from the first lesson.

  * Topics are FICTIONAL (eval/novel_docs.py). On a real topic the simulated
    learner answers from prior knowledge and the gain metric goes blind; on an
    invented topic the only way to answer is if the lesson taught it.

  * Self-evaluation (no baseline): personalisation differentiation (novice vs
    advanced lesson on the same topic, judged and blind-classified), faithfulness
    (grounding + citation validity), reliability (completion + latency). These
    describe the system; they are not on/off comparisons.

Run from backend/ with DATABASE_URL set to the tutor_eval database and the API
running. See the __main__ block for environment variables.
"""
import json
import os
import random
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
from learner import _deck_text, answer_from_tutorial, answer_without_tutorial, score_answers
from judge import judge_deck, score_judgment, citation_stats
from baselines import require_deck
import personalization as pz

Q.CALLS = None  # disable the shared call-log file; concurrent runs would race on it

BASE = os.environ.get("TUTOR_API", "http://127.0.0.1:8000").rstrip("/")
RUN_ID = os.environ.get("EVAL_RUN_ID", "adaptive")
OUT = HERE / "data" / "runs" / RUN_ID
RUNS = int(os.environ.get("EVAL_RUNS", "3"))
CONCURRENCY = int(os.environ.get("EVAL_CONCURRENCY", "4"))
QN = int(os.environ.get("EVAL_QUESTIONS", "6"))
# Lean mode skips the memory ablation (quiz + both follow-ups) and keeps only the
# self-evaluation metrics that go on the poster. Roughly halves per-run time.
LEAN = os.environ.get("EVAL_LEAN") == "1"

# The follow-up request is identical in both ablation arms. It is an explicit
# generation request (so both arms produce a lesson, not a clarifying question),
# and it says the learner struggled but NOT with what, so only recorded memory
# can target the weak spots. The contrast is therefore in TARGETING, not in
# whether a lesson is produced.
FOLLOWUP = ("Create a new two-slide follow-up lesson on {topic}. Cover only the parts I have been "
            "struggling with so far — keep it to two slides. Use headings and bullets, cite the "
            "uploaded material, and label any supplementary knowledge.")

TOPICS = [
    {"key": "vernalis_tide", "doc": "vernalis_tide.txt",
     "topic": "what causes the Vernalis Tide and why it matters for fishing"},
    {"key": "kessler_sort", "doc": "kessler_sort.txt",
     "topic": "how Kessler partitioning sorts a list"},
    {"key": "marrow_exchange", "doc": "marrow_exchange.txt",
     "topic": "how the marrow exchange keeps the grathe alive in the cold season"},
    {"key": "grenin_credit", "doc": "grenin_credit.txt",
     "topic": "how the Grenin credit system works, including earning, decay, transfer fees and the ceiling"},
    {"key": "tollan_engine", "doc": "tollan_engine.txt",
     "topic": "how the Tollan heat engine's efficiency depends on the hot and cold temperatures"},
    {"key": "saltire_protocol", "doc": "saltire_protocol.txt",
     "topic": "how the Saltire protocol sends glyphs reliably using acks, nacks, timeouts and collision backoff"},
]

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


def _request(method, path, body=None, upload=None, retries=3):
    headers, payload = {}, None
    if upload is not None:
        boundary = "----tutoreval"
        payload = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{Path(upload).name}"\r\n'
                   'Content-Type: text/plain\r\n\r\n').encode() + Path(upload).read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        headers["content-type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        payload, headers = json.dumps(body).encode(), {"content-type": "application/json"}
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(BASE + path, data=payload, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=900) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as e:
            last = RuntimeError(f"HTTP {e.code}: {method} {path}: {e.read().decode(errors='replace')[:300]}")
            if e.code < 500:  # client error: do not retry
                raise last
        except (urllib.error.URLError, TimeoutError) as e:
            last = RuntimeError(f"{type(e).__name__}: {method} {path}: {e}")
        time.sleep(2 * (attempt + 1))
    raise last


def timed(fn):
    start = time.monotonic()
    out = fn()
    return out, time.monotonic() - start


def setup_course(doc_path, topic, profile):
    """Create course, save profile, upload the source, run the survey."""
    cid = _request("POST", "/courses", {"title": "Eval: " + Path(doc_path).stem})["course_id"]
    saved = _request("POST", f"/courses/{cid}/onboarding", profile)
    if saved.get("profile") != profile:
        raise RuntimeError("onboarding profile mismatch")
    up = _request("POST", f"/courses/{cid}/documents", upload=doc_path)
    if up.get("status") != "ready" or up.get("chunks", 0) <= 0:
        raise RuntimeError(f"upload not ready: {up}")
    _request("POST", f"/courses/{cid}/survey", {})
    return cid


def generate_lesson(cid, text, artifact_id=None):
    """One graph turn. Returns (deck_or_None, latency, raw)."""
    body = {"text": text}
    if artifact_id:
        body["artifact_id"] = artifact_id
    raw, secs = timed(lambda: _request("POST", f"/courses/{cid}/messages", body))
    deck = raw.get("deck") if isinstance(raw, dict) else None
    try:
        require_deck(deck)
    except (ValueError, TypeError):
        deck = None
    return deck, secs, raw


def resolve_citation(chunk_id, source):
    try:
        resp = _request("GET", f"/chunks/{chunk_id}", retries=1)
    except RuntimeError:
        return False
    text = resp.get("text")
    return isinstance(text, str) and bool(text) and text in source


def lesson_request(topic):
    return (f"Create five concise slides teaching {topic}. Include headings, bullets, and optional "
            "explanatory notes. Adapt to my saved learner profile. Cite uploaded material and label "
            "additional knowledge as supplementary.")


def missed_indices(points):
    # a question is "missed" from the first lesson if it did not earn full credit
    return [i for i, p in enumerate(points) if p < 1.0]


def subset_score(points, idx):
    return mean(points[i] for i in idx) if idx else None


def _skim(deck):
    """A beginner's partial recall of a lesson: slide headings and the single
    first bullet, with no explanatory notes. Answering a quiz from this (rather
    than re-reading the whole lesson) means the learner gets the gist but misses
    precise details, so genuine, specific mistakes are recorded in memory."""
    return {"title": deck.get("title", ""),
            "slides": [{"heading": s["heading"], "bullets": s["bullets"][:1], "notes": None}
                       for s in deck["slides"]]}


def populate_memory_via_quiz(cid, topic, deck1, questions):
    """The real product loop: generate an app quiz, have the learner answer it
    from PARTIAL RECALL of the first lesson (so it genuinely struggles on
    details), and submit so the system records those specific mistakes into the
    learner model. Returns a short record."""
    quiz = _request("POST", f"/courses/{cid}/quizzes", {"topic": topic})
    qs = quiz.get("content", {}).get("questions", [])
    if not qs:
        raise RuntimeError("app quiz produced no questions")
    # answer each quiz stem from partial recall, not the full lesson
    stems = [{"q": q.get("stem", "")} for q in qs]
    ans = answer_from_tutorial(_skim(deck1), stems)
    answers = {q["id"]: a for q, a in zip(qs, ans)}
    graded = _request("POST", f"/artifacts/{quiz['artifact_id']}/quiz/submit",
                      {"answers": answers, "version_id": quiz["version_id"]})
    wrong = [g for g in graded.get("grades", []) if g.get("verdict") in ("wrong", "partial")]
    return {"quiz_artifact": quiz["artifact_id"], "quiz_questions": len(qs),
            "quiz_score": graded.get("score"), "quiz_total": graded.get("total"),
            "mistakes_recorded": len(wrong)}


def blind_profile_id(novice_deck, advanced_deck):
    """Show both lessons unlabeled in random order; ask which is for the beginner.
    Returns True if the judge picks the novice lesson correctly."""
    order = [("novice", novice_deck), ("advanced", advanced_deck)]
    random.shuffle(order)
    view = {name.upper() + "_LESSON": _deck_text(d) for name, (d) in [("A", order[0][1]), ("B", order[1][1])]}
    r = ask_json(
        'Two lessons teach the same topic, one written for a BEGINNER and one for an ADVANCED learner. '
        'Decide which lesson, A_LESSON or B_LESSON, was written for the beginner. Judge by depth, '
        'prerequisites, terminology and examples, not length. Return JSON {"beginner":"A"} or {"beginner":"B"}.',
        view)
    pick = str(r.get("beginner", "")).strip().upper()
    if pick not in ("A", "B"):
        raise ValueError(f"invalid blind judgment: {r}")
    picked_label = order[0][0] if pick == "A" else order[1][0]
    return {"correct": picked_label == "novice", "picked": picked_label, "raw_pick": pick}


def run_one(task, run_idx, questions, source):
    """One full (topic, run): ablation + personalisation + characterisation."""
    key, topic = task["key"], task["topic"]
    doc_path = str(HERE / "data" / "novel" / task["doc"])
    tag = f"{key}#{run_idx}"
    rec = {"topic_key": key, "topic": topic, "run": run_idx, "started_at": now(),
           "ablation": {}, "personalization": {}, "faithfulness": {}, "reliability": {}, "errors": []}
    try:
        # ---- initial lesson (novice) ----
        log(tag, "initial lesson")
        cid = setup_course(doc_path, topic, pz.NOVICE)
        deck1, lat1, raw1 = generate_lesson(cid, lesson_request(topic))
        rec["reliability"]["initial_completed"] = deck1 is not None
        rec["reliability"]["initial_latency"] = lat1
        if deck1 is None:
            rec["errors"].append(f"initial lesson invalid: {str(raw1)[:200]}")
            return rec
        rec["reliability"]["initial_slides"] = len(deck1["slides"])

        # ---- memory ablation (skipped in lean mode: not needed for the poster metrics) ----
        if not LEAN:
            # baseline comprehension from the first lesson (frozen questions)
            before_ans = answer_from_tutorial(deck1, questions)
            before = score_answers(questions, before_ans)
            missed = missed_indices(before["points"])
            rec["ablation"]["before_score"] = before["score"]
            rec["ablation"]["missed_indices"] = missed
            rec["ablation"]["missed_count"] = len(missed)
            rec["ablation"]["before_missed_score"] = subset_score(before["points"], missed)

            # MEMORY-ON: record quiz mistakes, then follow-up in the same course
            log(tag, "memory-on: quiz + follow-up")
            try:
                rec["ablation"]["memory_populate"] = populate_memory_via_quiz(cid, topic, deck1, questions)
            except Exception as e:
                rec["errors"].append(f"memory populate failed: {e}")
            deck_on, lat_on, raw_on = generate_lesson(cid, FOLLOWUP.format(topic=topic))
            rec["reliability"]["followup_on_latency"] = lat_on
            if deck_on is not None:
                on = score_answers(questions, answer_from_tutorial(deck_on, questions))
                rec["ablation"]["on_score"] = on["score"]
                rec["ablation"]["on_missed_score"] = subset_score(on["points"], missed)
                rec["ablation"]["gain_on_missed"] = (
                    None if not missed else subset_score(on["points"], missed) - subset_score(before["points"], missed))
            else:
                rec["errors"].append(f"memory-on follow-up invalid: {str(raw_on)[:150]}")

            # MEMORY-OFF: fresh course, same follow-up text, no recorded mistakes
            log(tag, "memory-off: fresh follow-up")
            cid_off = setup_course(doc_path, topic, pz.NOVICE)
            deck1_off, _, _ = generate_lesson(cid_off, lesson_request(topic))
            deck_off, lat_off, raw_off = generate_lesson(cid_off, FOLLOWUP.format(topic=topic))
            rec["reliability"]["followup_off_latency"] = lat_off
            if deck_off is not None:
                off = score_answers(questions, answer_from_tutorial(deck_off, questions))
                rec["ablation"]["off_score"] = off["score"]
                rec["ablation"]["off_missed_score"] = subset_score(off["points"], missed)
                rec["ablation"]["gain_off_missed"] = (
                    None if not missed else subset_score(off["points"], missed) - subset_score(before["points"], missed))
            else:
                rec["errors"].append(f"memory-off follow-up invalid: {str(raw_off)[:150]}")

            if rec["ablation"].get("gain_on_missed") is not None and rec["ablation"].get("gain_off_missed") is not None:
                rec["ablation"]["memory_benefit"] = rec["ablation"]["gain_on_missed"] - rec["ablation"]["gain_off_missed"]

        # ---- personalisation: advanced lesson on the same topic, differentiation ----
        log(tag, "personalization: advanced lesson")
        try:
            cid_adv = setup_course(doc_path, topic, pz.ADVANCED)
            deck_adv, lat_adv, raw_adv = generate_lesson(cid_adv, lesson_request(topic))
            if deck_adv is not None:
                diff = pz.differentiation(deck1, deck_adv)
                rec["personalization"]["differ"] = diff.get("differ")
                rec["personalization"]["direction_correct"] = diff.get("direction_correct")
                rec["personalization"]["note"] = diff.get("note")
                rec["personalization"]["blind"] = blind_profile_id(deck1, deck_adv)
            else:
                rec["errors"].append(f"advanced lesson invalid: {str(raw_adv)[:150]}")
        except Exception as e:
            rec["errors"].append(f"personalization failed: {e}")

        # ---- faithfulness on the initial lesson ----
        log(tag, "faithfulness")
        try:
            sj = score_judgment(deck1, judge_deck(deck1, source, topic, pz.NOVICE))
            rec["faithfulness"]["grounding"] = sj.get("grounded")
            rec["faithfulness"]["quality"] = sj.get("quality")
            cstats = citation_stats(deck1, lambda cid_: resolve_citation(cid_, source))
            rec["faithfulness"]["citation_validity"] = cstats.get("citation_validity")
            rec["faithfulness"]["citation_coverage"] = cstats.get("citation_coverage")
        except Exception as e:
            rec["errors"].append(f"faithfulness failed: {e}")

    except Exception as e:
        rec["errors"].append(f"run aborted: {type(e).__name__}: {e}")
    rec["finished_at"] = now()
    save(OUT / "runs" / f"{tag.replace('#', '_')}.json", rec)
    log(tag, "done", "errors=" + str(len(rec["errors"])))
    return rec


def author_questions(source, topic, n):
    """Detail-level questions. A general 5-slide lesson covers the gist, so to get
    genuine 'missed' items (and something a targeted follow-up can recover) the
    questions must probe the precise facts a concise lesson tends to omit."""
    result = ask_json(
        'Write exactly count comprehension questions about the topic, answerable only from the source. '
        'At least half must test PRECISE specifics: exact numbers, thresholds, the DIRECTION of an effect, '
        'quantitative rules or worked results, or the exact point the source flags as a common misconception. '
        'Avoid vague questions that could be answered without reading the source. Each reference answer must '
        'be precise and explicitly supported by the source. Return JSON '
        '{"questions":[{"q":"...","reference_answer":"..."}]}.',
        {"source": source, "topic": topic, "count": n})
    rows = result.get("questions")
    if not isinstance(rows, list) or len(rows) != n or not all(
            isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k].strip()
                                        for k in ("q", "reference_answer")) for r in rows):
        raise ValueError("Assessment question count or fields invalid")
    return rows


def freeze_questions():
    """Author + independently validate QN questions per topic once; cache to disk."""
    path = OUT / "questions.json"
    if path.exists():
        return json.loads(path.read_text())
    bank = {}
    for task in TOPICS:
        source = (HERE / "data" / "novel" / task["doc"]).read_text(encoding="utf-8")
        log("authoring questions:", task["key"])
        qs = author_questions(source, task["topic"], QN)
        valid = True
        try:
            validate_questions(source, qs)
        except ValueError as e:
            log("  validation flagged; one revision pass:", str(e)[:120])
            try:
                qs2 = author_questions(source, task["topic"], QN)
                validate_questions(source, qs2)
                qs = qs2
            except ValueError as e2:
                log("  still flagged; keeping best-effort questions:", str(e2)[:120])
                valid = False
        bank[task["key"]] = {"source": source, "questions": qs, "validated": valid}
    save(path, bank)
    return bank


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    smoke = os.environ.get("EVAL_SMOKE") == "1"
    tasks = TOPICS[:1] if smoke else TOPICS
    runs = 1 if smoke else RUNS
    if _request("GET", "/health").get("status") != "ok":
        raise SystemExit("API unhealthy")
    log(f"run_id={RUN_ID} topics={len(tasks)} runs={runs} concurrency={CONCURRENCY} smoke={smoke}")

    bank = freeze_questions()
    jobs = [(t, r) for t in tasks for r in range(1, runs + 1)]
    results = []
    conc = 1 if smoke else CONCURRENCY
    with ThreadPoolExecutor(max_workers=conc) as pool:
        futs = {pool.submit(run_one, t, r, bank[t["key"]]["questions"], bank[t["key"]]["source"]): (t["key"], r)
                for t, r in jobs}
        for fut in as_completed(futs):
            results.append(fut.result())
            save(OUT / "results.json", {"run_id": RUN_ID, "runs": runs, "topics": [t["key"] for t in tasks],
                                        "results": results, "updated_at": now()})
    log("all done:", len(results), "run records")
    save(OUT / "results.json", {"run_id": RUN_ID, "runs": runs, "topics": [t["key"] for t in tasks],
                                "results": results, "finished_at": now()})


if __name__ == "__main__":
    main()
