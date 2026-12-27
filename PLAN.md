# LLM Evaluation Harness: Project Plan

## What it does
Runs a fixed set of test cases against a model or prompt, scores each reply, saves everything and shows which cases got better or worse than an earlier run.

## Rules
1. **Free only.** OpenRouter `:free` models. Buy no credits.
2. **Local only.** No publishing, hosting or remote Git repository.
3. **You write the code.** The assistant explains, hints and reviews.
4. **Measured results only.** Never edit a test or score to make a run look better.
5. **No secrets in Git.** The API key stays in `.env`.
6. **Made-up or public test data only.** Free model providers may log prompts.

## Stack
| Need | Tool |
|---|---|
| Language | Python 3.12 |
| Model calls | OpenRouter with httpx, plus a fake model |
| Settings | python-dotenv |
| Data shapes | Pydantic |
| Database | PostgreSQL in Docker, psycopg 3 |
| API | FastAPI, uvicorn |
| Report | Streamlit |
| Tests | pytest |

## Folder layout
```
llm-eval-harness/
  src/harness/   models.py, adapters.py, scorers.py, db.py, runner.py, compare.py, api.py, cli.py
  app/           report.py
  cases/         cases.json
  prompts/       v1.txt, v2.txt
  sql/           schema.sql
  tests/
  .env.example
  docker-compose.yml
  requirements.txt
  README.md
```

## Free limits
Free models allow 20 requests per minute and 50 per day without bought credits (checked 27 December 2026; confirm on openrouter.ai). Failed calls count too.
- Build and test with the fake model.
- Wait at least 3 seconds between real calls.
- Save each reply as soon as it arrives, so a stopped run can resume.
- Count calls and stop before the daily limit.

## Phases

### 0. Setup
- [ ] Folder, virtual environment, local Git, `.gitignore`, `.env`
- [ ] PostgreSQL running with Docker Compose

**Done when:** Python connects and runs `SELECT 1`.

### 1. Test cases
- [ ] Pydantic model: `id`, `question`, `expected`, `scorer`, `tags`
- [ ] Reject duplicate IDs and unknown scorer names
- [ ] Write 20 cases with varied difficulty; check each expected answer yourself

**Done when:** a bad file gives a clear error.

### 2. Adapters
- [ ] One shape for all: `ask(prompt: str) -> str`
- [ ] `fake_ask` with fixed replies
- [ ] `openrouter_ask` with a timeout and limited retries on HTTP 429

**Done when:** both work through the same function call.

### 3. Scorers
- [ ] `exact`, `contains`, `regex`, `number` (with tolerance)
- [ ] Tests for passing, failing, empty and oddly formatted replies

**Done when:** all scorer tests pass without calling a model.

### 4. Runner and database
- [ ] Tables: `cases`, `runs`, `results`
- [ ] Store model name, prompt text, settings, time, raw reply, score and error
- [ ] Store the case content used in each run, so old runs stay meaningful
- [ ] Keep API errors separate from wrong answers
- [ ] CLI: `run`, `resume`, `rescore`

**Done when:** an interrupted run resumes without repeating calls.

### 5. Compare runs
- [ ] Label each case: regressed, improved, still passing, still failing
- [ ] Mark cases missing from either run
- [ ] Repeat cases whose result changes; one flip may be randomness

**Done when:** two fake runs give the expected lists.

### 6. API
- [ ] `POST /runs`, `GET /runs`, `GET /runs/{id}`, `GET /compare`
- [ ] Run long jobs in the background and bind to 127.0.0.1 only

**Done when:** a run can be started and read through `/docs`.

### 7. Report
- [ ] Streamlit: score per run, regressions, and replies side by side

**Done when:** you can see why a case failed.

### 8. Real use
- [ ] Compare two prompts, then two models
- [ ] Add a `sql_result` scorer for SalesPulse, using its read-only role and SQL guard
- [ ] Optional: LLM judge, checked against your own marks on 20 replies
- [ ] README with setup, results and limits

**Done when:** you can explain one real regression and its likely cause.

## Results (fill in only after measuring)
| Run | Model | Prompt | Passed | Errors | Regressions |
|---|---|---|---|---|---|
| | | | | | |

## Approved provider extension
The user explicitly requested direct Gemini API free-tier testing as an alternative to OpenRouter. Use existing HTTPX; do not add a Google SDK. Direct Gemini requires a Google AI Studio Free Tier project with billing disabled, a private GEMINI_API_KEY, an allowlisted currently free-tier model, explicit real-call approval and no automatic retries or paid fallback. Original results and all other local-only, no-secrets and honest-measurement rules remain in force.

