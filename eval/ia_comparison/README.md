# Instructional Agents Deck Comparison

This runner evaluates saved gradient descent and overfitting slide decks from Instructional Agents and Personalized Tutor. It scores visible slide content with one judge and keeps system names out of the judge requests. The default metrics are slide-only answerability, technical accuracy and clarity, core concept coverage, and source faithfulness. Add `coverage` to `--metrics` to include the earlier beginner and applied checklists.

## Comparison results

The poster reports the comparison of one deck per system on each of two topics, gradient descent and overfitting. Both systems used GPT-6 Luna. Gemini Flash scored the anonymized decks against the same criteria and topic readings.

| Metric | Instructional Agents | Personalized Tutor |
|---|---:|---:|
| Claims grounded in the readings | 26/113 (23.0%) | 42/63 (66.7%) |
| Mean technical accuracy / 5 | 4.5 | 5.0 |
| Core concepts covered | 7/8 | 7/8 |
| Slide-only answerability | 8.5/9 (94.4%) | 8.5/9 (94.4%) |

Both systems covered three of four core concepts in gradient descent and all four in overfitting. They scored 4.5/5 and 4/4 on answerability for those topics, respectively. One question that could be answered from its wording alone was excluded for both systems. Grounding counts claims stated in or directly derivable from the readings. IA included more material beyond the readings, particularly on benchmarking and validation design.

## Inputs

Provide a run directory for each topic. The defaults point to `eval/data/ia_comparisons/gradient_descent_luna_v1` and `eval/data/ia_comparisons/overfitting_luna_v1`. Both paths are configurable.

| File | Contents |
|---|---|
| `manifest.json` | `judge_model` with the same API model ID in both runs, `blind_key` mapping two anonymized deck IDs to system names, and `source_sha256` for the topic's reading. |
| `blind_decks.json` | The two anonymized IDs as keys. Each value is an ordered list of objects with an integer `slide` and a text `content` field containing the visible slide text or diagram transcription. Use consistent inclusion rules across decks. |
| `assessment.json` | Required for answerability. Its `questions` list uses objects with `id`, `q`, and `key` fields. |
| `results.json` | Required with `--recorded-grades`. Each deck ID maps to an object with `grades.grades`, a list of rows with `id`, `points`, and `reason`. Optional `<deck-id>.<question-id>-audit.json` files use the same row structure and supply reviewed grades. |

For accuracy, clarity, and source faithfulness, provide `gradient_descent.txt` and `overfitting.txt` in `--source-dir`. The default is `eval/data/ml/`. The runner checks each reading against the SHA-256 in its manifest. A fresh checkout needs the deck exports, frozen questions, and source files supplied locally.

## Run

For live scoring, install the existing backend requirements and configure `LLM_BASE_URL` and `LLM_API_KEY` for the OpenAI-compatible judge endpoint. Credentials can come from the environment or `--env-file`, which defaults to `backend/.env`.

```sh
backend/.venv/bin/python eval/ia_comparison/run.py \
  --gradient-descent-run eval/data/ia_comparisons/gradient_descent_luna_v1 \
  --overfitting-run eval/data/ia_comparisons/overfitting_luna_v1 \
  --source-dir eval/data/ml \
  --output-dir eval/data/ia_comparisons/reproduced_run
```

The runner writes `results.json`, input hashes in `manifest.json`, and the judge requests and responses to metric subdirectories. It sends the question text to the answerability control, then the questions and slides to the answering pass. The answer keys enter only the grading pass. It excludes self-contained questions from both systems’ answerability totals. Results describe slide content on these tasks.

## Replay saved scores

For an offline replay of the archived comparison, copy the matching `*.request.json` and `*.raw.json` files into an output directory with this layout.

| Archived folder | Output subdirectory |
|---|---|
| `automated_luna_v1` | `assessment/` |
| `accuracy_clarity_luna_v1` | `quality/` |
| `concept_coverage_luna_v1` | `concepts/` |
| `source_faithfulness_luna_v1` | `faithfulness/` |

```sh
backend/.venv/bin/python eval/ia_comparison/run.py \
  --offline --recorded-grades \
  --metrics answerability quality concepts faithfulness coverage \
  --output-dir eval/data/ia_comparisons/reproduced_run
```

The runner checks that cached responses match the judge model and request. Offline replay requires no credentials. Use a fresh output directory for a change to the inputs, rubric, or metrics. Store decks, credentials, judge responses, and generated results under the existing ignore rules.
