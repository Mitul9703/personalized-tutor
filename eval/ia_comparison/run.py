"""Score saved, anonymized Instructional Agents and Tutor slide decks."""

import argparse
from contextlib import nullcontext
from dataclasses import dataclass
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from unicodedata import normalize

import rubrics


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "eval/data"
TOPICS = ("gradient_descent", "overfitting")
DEFAULT_METRICS = ("answerability", "quality", "concepts", "faithfulness")
METRIC_DIRS = {
    "answerability": "assessment",
    "coverage": "assessment",
    "quality": "quality",
    "concepts": "concepts",
    "faithfulness": "faithfulness",
}
SUPPORT_LABELS = ("supported", "derived", "outside_source", "contradicted")


@dataclass(frozen=True)
class Case:
    topic: str
    directory: Path
    model: str
    labels: dict
    decks: dict
    questions: list
    reading: str
    hashes: dict


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, value):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    pending.replace(path)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def item_index(rows, ids, label):
    index = {row["id"]: row for row in rows}
    expected = set(ids)
    require(len(rows) == len(index) == len(expected) and index.keys() == expected,
            f"{label}: missing, repeated, or unexpected item IDs")
    return index


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def load_case(topic, directory, source_dir, metrics, recorded_grades):
    manifest_file = directory / "manifest.json"
    decks_file = directory / "blind_decks.json"
    manifest = read_json(manifest_file)
    decks = read_json(decks_file)
    labels = manifest["blind_key"]
    require(is_text(manifest["judge_model"]), f"{topic}: missing judge model")
    require(len(decks) == 2 and decks.keys() == labels.keys()
            and all(is_text(label) for label in labels.values()) and len(set(labels.values())) == 2,
            f"{topic}: supply two anonymized decks and two distinct labels")
    for blind, slides in decks.items():
        require(re.fullmatch(r"[A-Za-z0-9_-]+", blind), f"{topic}: invalid deck ID {blind!r}")
        require(isinstance(slides, list) and slides, f"{topic}/{blind}: no slides")
        numbers = [slide["slide"] for slide in slides]
        require(all(type(n) is int and n >= 1 for n in numbers) and len(set(numbers)) == len(numbers)
                and all(is_text(slide["content"]) for slide in slides), f"{topic}/{blind}: invalid slides")

    files = [manifest_file, decks_file]
    questions = []
    if "answerability" in metrics:
        assessment = directory / "assessment.json"
        questions = read_json(assessment)["questions"]
        require(questions and all(re.fullmatch(r"[A-Za-z0-9_-]+", q["id"])
                and is_text(q["q"]) and is_text(q["key"]) for q in questions), f"{topic}: invalid questions")
        require(len({q["id"] for q in questions}) == len(questions), f"{topic}: repeated question IDs")
        files.append(assessment)
        if recorded_grades:
            files.append(directory / "results.json")
            for blind in decks:
                for question in questions:
                    audit = directory / f"{blind}.{question['id']}-audit.json"
                    if audit.is_file():
                        files.append(audit)

    reading = ""
    if {"quality", "faithfulness"}.intersection(metrics):
        source = source_dir / f"{topic}.txt"
        content = source.read_bytes()
        require(sha256(content).hexdigest() == manifest.get("source_sha256"),
                f"{topic}: source hash does not match the manifest")
        reading = content.decode("utf-8")
        files.append(source)

    hashes = {str(path): sha256(path.read_bytes()).hexdigest() for path in files}
    return Case(topic, directory, manifest["judge_model"], labels, decks, questions, reading, hashes)


@dataclass(frozen=True)
class Judge:
    model: str
    output: Path
    client: object = None

    def ask(self, metric, tag, prompt, payload):
        directory = self.output / METRIC_DIRS[metric]
        directory.mkdir(parents=True, exist_ok=True)
        request_file = directory / f"{tag}.request.json"
        raw_file = directory / f"{tag}.raw.json"
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": prompt + "\n\nData follows in json.\n"
             + json.dumps(payload, ensure_ascii=False)},
        ]
        if request_file.exists() or raw_file.exists():
            require(request_file.is_file() and read_json(request_file) == messages,
                    f"{tag}: saved request has different inputs. Use a fresh output directory.")
        if raw_file.exists():
            raw = read_json(raw_file)
        else:
            require(self.client is not None, f"{tag}: response needed for offline replay: {raw_file}")
            save_json(request_file, messages)
            response = self.client.chat.completions.create(
                model=self.model, messages=messages, response_format={"type": "json_object"},
                temperature=0, max_tokens=5000,
            )
            choice = response.choices[0]
            raw = {"model": response.model, "finish": choice.finish_reason, "content": choice.message.content,
                   "usage": response.usage.model_dump() if response.usage else None}
            save_json(raw_file, raw)
        require(raw["model"] == self.model and raw["finish"] == "stop" and is_text(raw["content"]),
                f"{tag}: unexpected judge model or incomplete response")
        result = json.loads(raw["content"])
        require(isinstance(result, dict), f"{tag}: expected a JSON object")
        save_json(directory / f"{tag}.json", result)
        return result


def normalize_quote(value):
    return re.sub(r"\s+", " ", normalize("NFKC", value)).casefold().strip()


def quote_views(content):
    # PDF layout extraction can interleave two visual columns on each line.
    rows = [re.split(r"\s{3,}", line.strip(), maxsplit=1) for line in content.splitlines()]
    columns = [" ".join(row[i] for row in rows if len(row) == 2) for i in (0, 1)]
    return [normalize_quote(view) for view in (content, *columns)]


def verify_slide_quotes(quotes, deck, tag):
    views = {slide["slide"]: quote_views(slide["content"]) for slide in deck}
    for span in quotes:
        quote = normalize_quote(span["quote"])
        require(quote and any(quote in view for view in views.get(span["slide"], [])),
                f"{tag}: quote absent from slide {span['slide']}: {span['quote']!r}")


def score_coverage(judge, topic, blind, deck, metric):
    groups = rubrics.COVERAGE_CHECKS[topic] if metric == "coverage" else {"core": rubrics.CONCEPT_CHECKS[topic]}
    criteria = {item: definition for group in groups.values() for item, definition in group.items()}
    tag = f"{topic}.{blind}" + (".coverage" if metric == "coverage" else "")
    reply = judge.ask(metric, tag, rubrics.COVERAGE_PROMPT, {"criteria": criteria, "slides": deck})
    checks = item_index(reply["items"], criteria, tag)
    for name, check in checks.items():
        points = check["points"]
        require(type(points) is int and points in (0, 1) and bool(check["evidence"]) == bool(points)
                and is_text(check["reason"]), f"{tag}/{name}: invalid coverage score or evidence")
        verify_slide_quotes(check["evidence"], deck, f"{tag}/{name}")
    return {"scores": {group: {"covered": sum(checks[item]["points"] for item in names), "total": len(names)}
                       for group, names in groups.items()}, "checks": checks}


def score_quality(judge, case, blind, deck):
    tag = f"{case.topic}.{blind}"
    result = judge.ask("quality", tag, rubrics.QUALITY_PROMPT,
                       {"rubric": rubrics.QUALITY_RUBRIC, "topic": case.topic.replace("_", " "),
                        "reading": case.reading, "slides": deck})
    require(result.keys() == rubrics.QUALITY_RUBRIC.keys(), f"{tag}: unexpected rubric dimensions")
    numbers = {slide["slide"] for slide in deck}
    for name, item in result.items():
        require(type(item["score"]) is int and 1 <= item["score"] <= 5 and is_text(item["reason"])
                and item["slides"] and set(item["slides"]) <= numbers, f"{tag}/{name}: invalid quality score")
    return result


def score_faithfulness(judge, case, blind, deck):
    tag = f"{case.topic}.{blind}"
    claims = judge.ask("faithfulness", f"{tag}.claims", rubrics.CLAIM_EXTRACTION, {"slides": deck})["claims"]
    ids = [claim["id"] for claim in claims]
    require(claims and len(set(ids)) == len(ids) and all(is_text(c["claim"]) for c in claims),
            f"{tag}: invalid claims")
    verify_slide_quotes(claims, deck, tag)
    reply = judge.ask("faithfulness", f"{tag}.atomic-judgments", rubrics.CLAIM_JUDGMENT,
                      {"claims": [{"id": c["id"], "claim": c["claim"]} for c in claims], "reading": case.reading})
    judgments = item_index(reply["judgments"], ids, tag)
    counts = dict.fromkeys(SUPPORT_LABELS, 0)
    source = normalize_quote(case.reading)
    for claim_id, judgment in judgments.items():
        require(judgment["parts"], f"{tag}/{claim_id}: missing propositions")
        for part in judgment["parts"]:
            label = part["status"]
            require(label in counts and is_text(part["proposition"]) and is_text(part["reason"]),
                    f"{tag}/{claim_id}: invalid source-support judgment")
            quote = part["source_quote"]
            if label == "outside_source":
                require(quote is None, f"{tag}/{claim_id}: unexpected source quote")
            else:
                require(is_text(quote), f"{tag}/{claim_id}: missing source quote")
                if normalize_quote(quote) not in source:
                    # A judge may prepend a connecting word to a matching passage.
                    parts = quote.split(maxsplit=1)
                    remainder = parts[1] if len(parts) == 2 else ""
                    require(len(remainder.split()) >= 8 and normalize_quote(remainder) in source,
                            f"{tag}/{claim_id}: quote absent from source: {quote!r}")
                    quote = remainder
                part["verified_source_quote"] = quote
            counts[label] += 1
    return {"counts": counts, "faithful": counts["supported"] + counts["derived"],
            "total": sum(counts.values()), "claims": claims, "judgments": list(judgments.values())}


def question_control(judge, case):
    questions = [{"id": q["id"], "question": q["q"]} for q in case.questions]
    tag = f"{case.topic}.control"
    reply = judge.ask("answerability", tag, rubrics.QUESTION_CONTROL, {"questions": questions})
    control = item_index(reply["items"], (q["id"] for q in questions), tag)
    require(all(type(row["self_contained"]) is bool and is_text(row["reason"]) for row in control.values()),
            f"{tag}: invalid question control")
    return questions, control


def score_answerability(judge, case, blind, deck, questions, control, recorded):
    tag = f"{case.topic}.{blind}"
    ids = [q["id"] for q in questions]
    audits = {}
    if recorded is not None:
        grades = item_index(recorded[blind]["grades"]["grades"], ids, tag)
        for item in ids:
            path = case.directory / f"{blind}.{item}-audit.json"
            if path.is_file():
                audit = read_json(path)
                require(audit["id"] == item, f"{tag}: invalid audit ID in {path.name}")
                audits[item] = audit
    else:
        reply = judge.ask("answerability", f"{tag}.answers", rubrics.ANSWER_PROMPT,
                          {"slides": deck, "questions": questions})
        answers = item_index(reply["answers"], ids, tag)
        numbers = {slide["slide"] for slide in deck}
        for item, answer in answers.items():
            references = answer["slides"]
            require(isinstance(references, list) and set(references) <= numbers,
                    f"{tag}/{item}: invalid slide references")
            if references:
                require(is_text(answer["answer"]), f"{tag}/{item}: missing answer")
            else:
                answer["answer"] = None
        reply = judge.ask("answerability", f"{tag}.grades", rubrics.GRADE_PROMPT,
                          {"slides": deck, "answer_keys": case.questions, "answers": list(answers.values())})
        grades = item_index(reply["grades"], ids, tag)
        require(all(answers[item]["answer"] or row["points"] == 0 for item, row in grades.items()),
                f"{tag}: uncovered answers must receive zero")

    graded = {**grades, **audits}
    for item, row in graded.items():
        require(type(row["points"]) in (int, float) and row["points"] in (0, 0.5, 1)
                and is_text(row["reason"]), f"{tag}/{item}: invalid answer grade")
    retained = [item for item in ids if not control[item]["self_contained"]]
    points = {item: graded[item]["points"] for item in ids}
    return {"original_points": sum(points.values()), "original_questions": len(ids),
            "retained_points": sum(points[item] for item in retained), "retained_questions": len(retained),
            "grades": graded, "overridden_grades": {item: grades[item] for item in audits}}


def evaluate(case, judge, metrics, recorded_grades):
    questions, control = question_control(judge, case) if "answerability" in metrics else ([], {})
    recorded = read_json(case.directory / "results.json") if recorded_grades and questions else None
    systems = {}
    for blind, deck in case.decks.items():
        results = {}
        for metric in metrics:
            if metric == "answerability":
                results[metric] = score_answerability(judge, case, blind, deck, questions, control, recorded)
            elif metric == "quality":
                results[metric] = score_quality(judge, case, blind, deck)
            elif metric == "faithfulness":
                results[metric] = score_faithfulness(judge, case, blind, deck)
            else:
                results[metric] = score_coverage(judge, case.topic, blind, deck, metric)
        systems[case.labels[blind]] = results
    return {"question_control": control, "systems": systems}


def connect(env_file):
    from openai import OpenAI

    sys.path.insert(0, str(ROOT / "backend"))
    from app.config import Settings

    settings = Settings(_env_file=env_file)
    require(is_text(settings.llm_api_key), "Live scoring requires LLM_API_KEY in the environment or env file")
    return OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key, timeout=100, max_retries=1)


def main():
    archive = DATA / "ia_comparisons"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gradient-descent-run", type=Path, default=archive / "gradient_descent_luna_v1")
    parser.add_argument("--overfitting-run", type=Path, default=archive / "overfitting_luna_v1")
    parser.add_argument("--source-dir", type=Path, default=DATA / "ml")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / "backend/.env")
    parser.add_argument("--metrics", nargs="+", choices=METRIC_DIRS, default=DEFAULT_METRICS)
    parser.add_argument("--recorded-grades", action="store_true", help="Reuse saved answerability grades and audits")
    parser.add_argument("--offline", action="store_true", help="Require saved judge responses and make no API calls")
    args = parser.parse_args()
    metrics = tuple(dict.fromkeys(args.metrics))

    try:
        directories = [path.resolve() for path in (args.gradient_descent_run, args.overfitting_run)]
        output = args.output_dir.resolve()
        require(output not in directories, "Use an output directory distinct from the input run directories")
        cases = [load_case(topic, path, args.source_dir.resolve(), metrics, args.recorded_grades)
                 for topic, path in zip(TOPICS, directories, strict=True)]
        models = {case.model for case in cases}
        require(len(models) == 1, "Both input runs must specify the same judge model")
        model = models.pop()
        output.mkdir(parents=True, exist_ok=True)
        manifest = {"judge_model": model, "metrics": list(metrics), "recorded_grades": args.recorded_grades,
                    "inputs": {case.topic: case.hashes for case in cases}}
        manifest_file = output / "manifest.json"
        with (output / ".lock").open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if manifest_file.exists():
                require(read_json(manifest_file) == manifest,
                        "Saved run has different inputs or metrics. Use a fresh output directory.")
            else:
                save_json(manifest_file, manifest)
            client_context = nullcontext() if args.offline else connect(args.env_file)
            with client_context as client:
                judge = Judge(model, output, client)
                results = {case.topic: evaluate(case, judge, metrics, args.recorded_grades) for case in cases}
            save_json(output / "results.json", results)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Evaluation failed: {error}\n")
    print(f"Evaluation results saved to {output / 'results.json'}")


if __name__ == "__main__":
    main()
