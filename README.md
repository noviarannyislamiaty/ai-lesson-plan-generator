# AI Lesson Plan & Differentiated Worksheet Maker

A generator for tutoring businesses and teachers. You give it a subject, grade, topic, learning objective, lesson length and class profile (how many learners need support, how many work at grade level, how many are ready for extension). It returns:

- a **structured lesson plan**: objectives tagged with Bloom's levels, plus warm-up, direct instruction, guided practice, independent practice and exit ticket, with minutes that add up exactly to the lesson length;
- **three differentiated worksheets** (Support / Core / Extension) with answer keys;
- exports to **DOCX, Markdown, HTML and JSON**;
- a **quality report** that re-checks timing, Bloom coverage, every answer in the key, and the readability and difficulty of each worksheet level.

Portfolio project for a fictional client, **Brightpath Tutoring Co. (fictional)**. All exercise templates, contexts and wording are original. No textbook content and no curriculum brand is used.

![Lesson timeline](docs/lesson_timeline.png)

## Client problem

A small tutoring company runs mixed-ability groups. Its tutors were spending about an evening per lesson on three jobs:

1. writing a plan whose phase timings actually fit the session,
2. writing the same practice set three times at different levels, and
3. writing answer keys, where mistakes slipped into printed sheets.

The company wanted a draft generator, but it did not trust LLM output for answer keys or timing. Every package therefore had to be checked automatically before a tutor saw it.

## Solution

```
LessonRequest (pydantic)
      │
      ├── backend="offline" (default) ──► Template engine ─► content bank (4 math topics,
      │                                    planner.py          parametrized + seeded)
      │
      └── backend="claude" ─────────────► Claude adapter: JSON-schema structured output
                                           llm_adapter.py      → pydantic validation → LessonPackage
                                │
                                ▼
                     Quality checker (quality.py)
                     • phase minutes == duration, fixed phase order, no phase < 3 min
                     • ≥4 Bloom levels, ≥1 higher-order objective, extension mostly Analyze+
                     • every answer recomputed by an independent solver (solvers.py)
                     • Flesch-Kincaid grade per worksheet + support readable for the grade
                     • difficulty gradient support < core < extension
                                │
                                ▼
                 Exporters: DOCX (python-docx) · Markdown · print-ready HTML · JSON
                 Interfaces: CLI (lessonforge.cli) · FastAPI (lessonforge.api)
```

Key design choices:

- **Offline deterministic engine is the default.** The same request and seed always give the same package. Tests and demos need no network or API key.
- **Answers are computed twice, by separate code.** `content_bank.py` computes each answer while it builds the exercise. `solvers.py` re-derives the answer from the exercise's `kind` + `params`. The checker accepts equivalent forms (`3/4`, `0.75`, `x = 0.75`) and flags real mistakes.
- **LLM output is never trusted blindly.** The Claude adapter asks for JSON that matches a strict schema generated from pydantic models (closed objects, all fields required) and validates the reply with pydantic. Each item comes back with `kind` + `params_json` where possible, so the same solver re-checks the answer. Items the model marks `free` are counted as *not machine-checkable* rather than silently passed. The request also asks for server-side model fallback in case the primary model declines.
- **Differentiation is measurable, not just labelled.** Each item has a transparent difficulty score: solution steps + 0.6·log10(largest number) + 1 if it is a word problem. Each worksheet gets a Flesch-Kincaid grade (built-in syllable counter, no extra dependencies).

### Offline content bank

| Topic | Support | Core | Extension |
|---|---|---|---|
| Fractions | same-denominator addition, simplifying | unlike-denominator add/subtract | remaining-fraction word problem, division with reasoning, error analysis of `a/b + c/d = (a+c)/(b+d)` |
| Linear equations | `x + a = b`, `ax = b` | `ax ± b = c` (negative solutions included) | variable on both sides, rental-cost equation with interpretation |
| Area & perimeter | rectangle P and A | triangle area, missing side from area | L-shape area, L-shape perimeter (why it equals the original rectangle's) |
| Percentages | 10/25/50 % of a number | any % of a number, price increase/decrease | reverse percentage, percentage change with growth/decline analysis |

Topics outside the bank raise `UnsupportedTopic` (HTTP 422 from the API) and point to the Claude backend.

## How to run

```bash
python3 -m pip install -r requirements.txt

# CLI: writes .md, .html, .docx, .json and .quality.json
python3 -m lessonforge.cli samples/fractions_grade5.json --out outputs --strict

# API
uvicorn lessonforge.api:app --reload
curl -X POST localhost:8000/generate -H 'content-type: application/json' \
     -d @samples/percentages_grade7.json
# also: POST /generate/markdown, POST /generate/html, GET /health

# Tests
python3 -m pytest -q

# Rebuild demo outputs, charts and docs/demo_results.json
python3 scripts/make_demo.py
```

Optional live mode: `pip install anthropic`, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`, then pass `--backend claude` (default model `claude-opus-5-5`).

**Honesty note:** the Claude adapter was **not called against the live API** for this portfolio because no API key was available. It is covered by tests that use a fake client returning canned JSON: request shape, schema strictness, parsing, pydantic validation, refusal and invalid-JSON handling, and answer re-checking of LLM items. All numbers below come from the offline engine.

## Measured demo results

From `python3 scripts/make_demo.py` (full output in `docs/demo_results.json`). The benchmark covers 4 sample requests × 200 seeds × 6 lesson lengths (30–120 min), on a standard cloud dev container:

| Metric | Result |
|---|---|
| Packages generated and checked | **4,800** |
| Packages passing all 11 quality checks | **4,800 / 4,800** |
| Answer-key items recomputed by the independent solver | **104,400**, all matching |
| Generate + check time per package | **1.04 ms mean**, 4.65 ms p95 |
| Planted wrong answers (off-by-one, sign flip, doubled) | **1,200 / 1,200 detected** |
| Correct answers rewritten in another form (decimal) | **0 false alarms out of 400** |
| Pytest | **72 passed** |

Differentiation gradient (means over 200 seeds at each sample's own lesson length):

| Topic | Difficulty S / C / E | FK grade S / C / E |
|---|---|---|
| Area & perimeter | 1.54 / 2.86 / 4.73 | 1.63 / 3.66 / 9.49 |
| Fractions | 1.58 / 3.50 / 4.14 | 0.38 / 3.12 / 8.14 |
| Linear equations | 1.74 / 2.83 / 4.36 | -1.46 / 2.38 / 7.58 |
| Percentages | 2.13 / 3.64 / 5.25 | -1.23 / 3.12 / 8.70 |

![Differentiation gradient](docs/differentiation_gradient.png)

Notes on reading these numbers:

- Flesch-Kincaid has no lower bound. Negative grades mean very short sentences with short words, which is the intended style for support sheets. FK was designed for prose, so it is a rough signal on maths items that are mostly numbers.
- The difficulty score is a transparent heuristic, not a calibrated psychometric measure.
- The checker found a real bug during development. The first percentage-change generator floored a non-integer attendance figure (50 → 57 students for "+15 %"), so the key said 15 % while the true change was 14 %. The fix only picks start values that give a whole number of students. After the fix, 6,000 further packages passed.

## Project layout

```
lessonforge/
  models.py        pydantic schemas (request, plan, phases, worksheets, package)
  content_bank.py  original parametrized exercise generators for 4 topics
  planner.py       offline template engine + exact-sum time allocation
  solvers.py       independent answer recomputation, answer parsing, difficulty score
  readability.py   Flesch-Kincaid grade + syllable counter
  quality.py       quality checker and report
  llm_adapter.py   Claude structured-output adapter (pydantic-validated)
  exporters.py     Markdown / HTML / DOCX / JSON export
  generator.py     backend selection
  api.py, cli.py   FastAPI service and command-line tool
samples/           4 example requests
scripts/make_demo.py
docs/              demo charts + demo_results.json
outputs/           generated example packages (DOCX, HTML, MD, JSON, quality report)
tests/             72 pytest tests
```

## Limitations

- The offline bank covers four maths topics. Other subjects need the Claude backend, and its free-text items are not machine-checked.
- Readability and difficulty are heuristics. A tutor should still review each package before printing.
- Lesson phase weights are fixed defaults (12/22/22/30/14 %). Different pacing means editing `PHASE_WEIGHTS`.
