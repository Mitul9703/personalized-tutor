# Personalized Tutor

A personalized tutor that turns a learner's own course files into study material
they can steer. Upload a PDF or text file and a team of LLM agents builds slides,
docs, mind maps, quizzes, and flashcards pitched at your level. You can reshape any
slide, card, or node just by chatting with it, every claim is cited back to the
exact passage it came from, the tutor remembers what you get wrong and adapts the
next lesson, and every change is saved as a version you can undo.

This is the CSE 598 Agentic AI capstone project, Group 14. Stakeholder: Huaiyuan Yao.

## Poster

![Personalized Tutor project poster](assets/poster.png)

## What it does

- **Builds from your own files.** Upload a PDF or text file. It is chunked,
  embedded, and mapped into a clickable course map.
- **Five content types.** Slides, docs, mind maps, quizzes, and flashcards, plus a
  question-and-answer tutor that answers from your material with citations.
- **Personalized.** A learner model holds your level, goal, and background, and the
  planner reads it before building each lesson, so a beginner and an advanced learner
  get different lessons on the same topic.
- **Interactive.** Ask in plain chat ("simplify slide 2", "add an example", "go
  deeper", "quiz me"). Any single piece can be re-taught or edited, and each edit is
  a new version you can restore.
- **Grounded.** Every slide is labeled `source` or `supplementary`. Source pieces
  must cite real chunk IDs, and the tools reject made-up IDs. A Critic agent checks
  each claim against the chunk it cites before the lesson is saved.
- **Remembers mistakes.** Graded quizzes and flashcards feed the learner's wrong
  answers into the tutor's notes, which shape the next lesson.

## See it in action

These are real screenshots from the running app, built from an uploaded gradient descent reading.

**Lessons built from your file, and questions answered with citations**

![Generated slides and a cited answer in chat](assets/screenshots/slides.jpg)

A lesson generated from the uploaded reading. Each slide has developed bullets with bold key terms and rendered math, a "from your materials" tag, the source file it was built from, and an "Ask about this slide" button. On the left, the question "why do we subtract the gradient?" is answered with a citation back to the exact source passage.

**Grounded quizzes, graded by meaning**

![A quiz generated from the material](assets/screenshots/quiz.jpg)

A quiz built from the material. Every question is tagged "from your materials", and answers are graded by meaning rather than exact match.

**Mind maps, with every node tied to the source**

![A mind map with per-node source tags](assets/screenshots/mindmap.jpg)

The same topic as a mind map. Each node carries a "from materials" tag, a node added from general knowledge is marked supplementary, and clicking a node shows its detail and citation.

**The tutor remembers you**

![The learner profile showing the tutor's running notes](assets/screenshots/memory.jpg)

The learner profile shows the running notes the tutor keeps. Here it has recorded the learner's level and goal, and that they asked why gradient descent subtracts the gradient. These notes are read before each new lesson, so the next lesson adapts.

## How it works

Each chat turn runs through a small agent graph:

```
Student message
     -> Router      decides what the student wants (teach, edit, answer, revert, quiz, ...)
     -> Planner     plans the lesson from retrieved chunks and the learner model
     -> Builder     writes the slides, doc, mind map, quiz, or flashcards
     -> Critic      checks every claim is supported by its cited chunk; sends bad drafts back
     -> Finalize    saves a new version and shows it in chat with its sources
```

Supporting pieces: a **QA tutor** that answers questions with citations, a **Grader**
that marks quiz answers right, partial, or wrong, and a **Memory updater** that writes
mistakes into the learner model. Everything is grounded by construction: content is
tagged `source` or `supplementary`, and source content must cite real chunks.

**Stack:** LangGraph, FastAPI, React, Vite, TypeScript, Tailwind, Postgres with the
pgvector extension, `BAAI/bge-small-en-v1.5` embeddings run locally, and an OpenAI
chat model (gpt-6-luna) through the OpenAI SDK.

## Repository structure

- `backend/` the FastAPI backend: the agent graph, ingestion, storage, and the API
- `frontend/` the React app: chat on one side, the artifact panel with version history on the other
- `eval/` the evaluation harness: datasets, metrics, and the runners described below
- `docker-compose.yml` Postgres with the pgvector extension

The backend and frontend are fully separate and talk only over the HTTP API.

## Setup and run

You need Docker, Python 3.11 or newer, and Node.js.

**1. Start the database.** From the repository root:

```
cp .env.example .env
docker compose up -d
```

This runs Postgres with pgvector on port 5432.

**2. Set up and run the backend.** From `backend/`:

```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then add your model API key in .env
python -m app.store.init_db # creates the pgvector extension and the tables
uvicorn app.main:app --reload
```

Check it is up at http://localhost:8000/health. The model provider is set in
`backend/.env` (`LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`), so
switching providers later is a config change.

**3. Set up and run the frontend.** From `frontend/`:

```
npm install
cp .env.example .env        # VITE_API_BASE_URL points at the backend
npm run dev
```

Open the URL Vite prints (http://localhost:5173 by default), upload a file, and
start a course.

## Evaluation

We evaluated three things: how the system compares to baselines on content quality,
how well it personalizes and stays grounded, and whether its memory of mistakes helps.
Where possible we held the base model fixed (gpt-6-luna) so that differences reflect
the workflow and not the model, and we say when a comparison uses different models.
Within each comparison every system was scored by the same independent LLM judge.
These are preliminary, judge-based results on small samples.

### 1. Proposed system vs one-shot baselines

Two one-shot baselines on two datasets. **Single-call** generates once from all
chunks of the source. **Fixed RAG** retrieves the top 8 chunks and generates once.
A third baseline, Instructional Agents, is the stakeholder's own system and is
compared separately in section 2.

- Datasets: a machine-learning set (gradient descent, overfitting, backpropagation)
  and a college set from Dive into Deep Learning (Adam, momentum, RMSProp).
- Sample: 6 topics, 3 runs each (18 scored lessons per system).
- Metrics (the same set we used in Milestone 2): answerability (answer 5 fixed,
  withheld questions using only the lesson), quality (judge mean of alignment,
  appropriateness, and accuracy, 1 to 5), groundedness (source-labeled slides
  supported by the source), and citation validity (citations that resolve to real
  source text).

| System | Answerability | Quality / 5 | Groundedness | Citation validity |
|---|---:|---:|---:|---:|
| **Personalized Tutor (ours)** | **78%** | 4.46 | 97% | **100%** |
| Single-call baseline | 72% | **4.69** | 99% | 94% |
| Fixed RAG baseline | 62% | 4.67 | 99% | 97% |

**Reading the table.** On these six topics the proposed system had the highest
answerability (78%, against 72% and 62%), and all of its citations resolved to the
source (100%, against 94% and 97%). The single-call and RAG baselines scored a little
higher on raw quality (about 4.67 against 4.46) and were faster (under 10 seconds
against about 40 seconds, since the proposed system runs several agents and a
verification step). Groundedness was similar for all three (97% to 99%). The two
baselines generate a lesson in a single step and stop there; the proposed system is
built around a different goal, letting the learner interact with and adapt the lesson
after it is made. Those parts are measured in sections 2, 3, and 4, not in this table.

### 2. Comparison with Instructional Agents

Instructional Agents is the stakeholder's own multi-agent course generator
(https://github.com/Hyan-Yao/instructional_agents). A team member ran a blind
comparison on two topics, gradient descent and overfitting. Both systems generated a
beginner lesson from the same reading, and the same independent judge (Gemini Flash)
scored the anonymized decks against the same rubric. Slide count and visual polish
were not scored. We report it two ways.

**As each system is typically run** (Instructional Agents on its default GPT-4o mini,
our tutor on gpt-6-luna):

| Metric | Instructional Agents | Personalized Tutor |
|---|---:|---:|
| Mean quality / 5 | 2.50 | **4.83** |
| Slide-only answerability | 60% | **95%** |
| Claims supported by the reading | 54% | **84%** |

**On the same model (both gpt-6-luna)**, which isolates the workflow from the model:

| Metric | Instructional Agents | Personalized Tutor |
|---|---:|---:|
| Technical accuracy / 5 | 4.5 | **5.0** |
| Slide-only answerability | 94% | 94% |
| Core concepts covered | 7 / 8 | 7 / 8 |
| Claims traceable to the reading | 23% | **67%** |

Both systems produced usable beginner lessons, with different strengths. Instructional
Agents covered more techniques and applications, for example a broader set of
regularization methods for overfitting and batch and momentum variants for gradient
descent, which fits its purpose as an instructor-facing tool for building a whole
course. The proposed system produced shorter, more focused decks with a worked
numerical example and a self-check, and its content and citations stayed closer to the
specific uploaded reading (source support 84% against 54% as each ships, and 67%
against 23% on the same model). Its citation entries resolved to the uploaded reading;
the Instructional Agents decks did not carry citations traceable to it, which is
consistent with it not being designed to cite one specific source. On the same model
the two were even on answerability and core concepts, so the main measured difference
is how closely each stays to the provided reading. This follows from the two systems
having different goals: Instructional Agents builds a course from a topic, and the
proposed system builds a lesson grounded in the learner's own file. Because the
end-to-end run also differs in model, we show the same-model run alongside it.

### 3. Personalization and faithfulness

To measure personalization without the model answering from prior knowledge, we used
6 invented topics the model has never seen, 3 runs each (60 lessons). On an invented
topic, any score reflects what the lesson taught.

| What we measured | Result |
|---|---|
| Teaches to the learner's level (blind judge tells beginner vs advanced lesson apart) | 59 / 60 (98%) |
| Claims grounded in the learner's source | 93% |
| Citations resolve to real source text | 100% |
| Lesson quality (alignment, appropriateness, accuracy; 1 to 5) | 4.68 / 5 |
| A valid lesson is produced (reliability) | 60 / 60, 0 failures |

### 4. Memory and adaptation

We tested whether remembering a learner's quiz mistakes improves a follow-up lesson.
The learner takes a lesson, is quizzed, and asks for a follow-up. In the memory-on
run the mistakes are recorded in the learner model and the follow-up is generated
with that memory; in the memory-off run the follow-up is generated with no memory of
the mistakes. We score each follow-up only on the questions the learner first missed.

We ran this across 6 invented topics, 3 runs each. The score is the fraction of the
originally-missed questions the follow-up recovers, from 0 to 1.

| Follow-up | Recovery with memory | Recovery without memory | Benefit of memory |
|---|---:|---:|---:|
| Short and targeted (2 slides) | 0.25 | 0.07 | **+0.18** |
| Unbounded (re-teach everything) | 0.33 | 0.29 | +0.04 |

With the short, targeted follow-up, the memory-on lesson recovered more of the missed
questions than the memory-off lesson (0.25 against 0.07). With the unbounded follow-up
the two were close (0.33 against 0.29), since a full re-teach tends to cover the missed
material either way. So in this setup the recorded mistakes mattered mainly when the
follow-up was short and had to choose what to cover. This is a small, preliminary
sample: with the short follow-up, memory-on scored higher in 4 of the 14 runs where
both sides produced a valid lesson, the two were equal in 9, and memory-off was higher
in 1. We read it as a modest, direction-level result rather than a strong claim.

### Reproduce the evaluation

The runners live in `eval/`:

- `baseline_eval.py` runs our system and the single-call and RAG baselines and scores
  them with the Milestone-2 metrics.
- `ia_comparison/` runs and replays the blind Instructional Agents comparison, with its
  judge requests, responses, and saved decks as evidence.
- `adaptive_eval.py` runs the personalization, faithfulness, and memory experiments on
  the invented topics.

Run them from `backend/` with the database up and `TUTOR_API` pointing at the API.

## Team and contributions

Group 14. Each member owns a part of the system. Pull requests and commits are the evidence.

| Name | GitHub | Contributions | Evidence |
|---|---|---|---|
| Mitul Krishna Balamurugan | [@Mitul9703](https://github.com/Mitul9703) | Set up the agent graph (Router, Planner, Builder, Critic) and the backend, and the grounded slide generation with citation resolution. Added the doc and mind map content types and content-type routing, extended the Critic to every content type, and built the markdown and LaTeX and diagram rendering, the PDF export, and the UI. Built the final evaluation harness and baseline comparisons. | PRs [#5](https://github.com/Mitul9703/personalized-tutor/pull/5), [#6](https://github.com/Mitul9703/personalized-tutor/pull/6), [#7](https://github.com/Mitul9703/personalized-tutor/pull/7); [commits](https://github.com/Mitul9703/personalized-tutor/commits/main?author=Mitul9703) |
| Harshith Kurakula | [@kharshith005](https://github.com/kharshith005) | Built the learner onboarding and the learner model that drives personalization, the profile and context the planner reads before each lesson. Led the Milestone 2 evaluation: the school and college pilot with validated metrics, and the Instructional Agents comparison. | PRs [#4](https://github.com/Mitul9703/personalized-tutor/pull/4), [#8](https://github.com/Mitul9703/personalized-tutor/pull/8), [#10](https://github.com/Mitul9703/personalized-tutor/pull/10); [commits](https://github.com/Mitul9703/personalized-tutor/commits/main?author=kharshith005) |
| Ephraim Thomas Jacob | [@EphraimTJ](https://github.com/EphraimTJ) | Built the grounded question-and-answer tutor agent end to end, including storing and returning citations on chat answers and showing cited answers in the chat panel. Fixed LaTeX and markdown rendering across agent output, chat, and notes, and the Mermaid diagrams. | PRs [#2](https://github.com/Mitul9703/personalized-tutor/pull/2), [#9](https://github.com/Mitul9703/personalized-tutor/pull/9); [commits](https://github.com/Mitul9703/personalized-tutor/commits/main?author=EphraimTJ) |
| Manav Ananthakumar | [@DoomDust7](https://github.com/DoomDust7) | Built the quizzes feature end to end: the quiz schema and generator agent, the grader agent, the create and submit endpoints, and the quiz view with graded, cited feedback. The grader also feeds a learner's mistakes into the tutor's memory. | PR [#1](https://github.com/Mitul9703/personalized-tutor/pull/1); [commits](https://github.com/Mitul9703/personalized-tutor/commits/main?author=DoomDust7) |
| Shashank Reddy Mundlapudi | [@shashankreddym18](https://github.com/shashankreddym18) | Built the flashcards feature end to end: the flashcard schema and generator agent, the create and edit endpoints, and the flashcard view with editing. | PR [#3](https://github.com/Mitul9703/personalized-tutor/pull/3); [commits](https://github.com/Mitul9703/personalized-tutor/commits/main?author=shashankreddym18) |

## Environment and secrets

Secrets live in `.env` files and are never committed. Copy each `.env.example` to
`.env` and fill in the values. The chat model is set in `backend/.env`, so moving
from OpenAI to the ASU CreateAI key later is a config change.

## Demo video

A full walkthrough of the app: uploading a file, generating a lesson, steering it in
chat, and the tutor adapting. Click to play.

[![Watch the demo video](assets/screenshots/demo-thumb.jpg)](assets/demo.mp4)
