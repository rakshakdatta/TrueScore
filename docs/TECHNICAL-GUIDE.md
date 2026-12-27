# Technical guide

Run commands in this guide from the repository root.

**A local LLM evaluation workbench for reproducible runs, reliable scoring and regression analysis.**

TrueScore runs fixed test cases against a model or prompt, saves the replies, scores them and shows what changed between experiments. It is an evaluation harness, not a trained language model.

Built with **Python, PostgreSQL, FastAPI and Streamlit**. Development uses deterministic fake adapters; optional real experiments use OpenRouter free models or a confirmed Google Gemini Free Tier project. The application runs locally without hosting or deployment.

## Features

- **Validated datasets:** a 20-case synthetic starter suite, JSON import, duplicate-ID rejection and scorer validation.
- **Reproducible experiments:** frozen questions, expected answers, prompt text, settings and content hashes.
- **Multiple adapters:** deterministic fixtures, OpenRouter `:free` models and direct Gemini through HTTPX.
- **Deterministic scoring:** exact match, substring, full regex and numeric comparison with an absolute tolerance.
- **Durable execution:** replies are saved before scoring; interrupted runs can resume without repeating saved results.
- **Case-level comparisons:** improvements, regressions, unchanged outcomes, missing cases and changed references.
- **Evidence inspection:** raw replies beside expected answers, error categories, token metadata and JSON exports.
- **Repeated cases and rescoring:** investigate variation and create score revisions while preserving original evidence.
- **Budget controls:** explicit real-call approval, bounded attempt counts, persistent local quotas and no paid-model fallback.
- **Optional SQL scoring:** compare query results through SalesPulse's existing SQL guard and read-only database role.

The dashboard includes Overview, New evaluation, Run explorer, Compare runs, Test cases and How it works.

## Stack

| Component | Technology |
| --- | --- |
| Language | Python 3.12 |
| API | FastAPI and Uvicorn |
| Dashboard | Streamlit |
| Database | PostgreSQL 17 in Docker Compose |
| Database access | Psycopg 3 |
| Validation | Pydantic |
| Model requests | HTTPX |
| Configuration | python-dotenv |
| Tests | pytest and HTTP mock transports |

## Architecture

```mermaid
flowchart LR
    Dashboard[Streamlit dashboard] --> API[Local FastAPI API]
    API --> Runner[Evaluation runner]
    CLI[Command-line interface] --> Runner
    Runner --> Adapter[Fake / OpenRouter / Gemini adapter]
    Runner --> Database[(PostgreSQL evidence)]
    Runner --> Scorers[Deterministic scorers]
    Database --> Comparison[Case-level comparison]
    Comparison --> API
```

Each run stores its inputs before execution. The runner reserves an attempt, calls an adapter, commits the received reply and then scores it. A per-run PostgreSQL advisory lock prevents simultaneous execution of the same run; a shared lock serialises real-call budget reservations.

The main tables are `cases`, `runs` and `results`. `run_cases` records trial membership, `call_attempts` records reservations and receipts, and `score_revisions` preserves additive rescoring history.

## Getting started

### Requirements

- Python 3.12 with pip.
- Git.
- Docker Desktop running Linux containers.

The supplied launcher has been tested on Windows PowerShell 5.1.

### Install

```powershell
git clone https://github.com/rakshakdatta/TrueScore.git
cd TrueScore
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Setup creates an isolated virtual environment, installs the declared dependencies, generates local database credentials, starts PostgreSQL, applies the additive schema and creates fixture demo runs. An existing `.env` and existing data are preserved. No model key is required for the fake workflow.

### Start

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

| Service | Local address |
| --- | --- |
| Dashboard | [127.0.0.1:8502](http://127.0.0.1:8502) |
| Interactive API docs | [127.0.0.1:8010/docs](http://127.0.0.1:8010/docs) |
| PostgreSQL | `127.0.0.1:5434` |

The launcher starts the database, API and dashboard. If a healthy instance is already running, it prints the existing links. A healthy API can also be reused when starting a missing dashboard. Unrecognised occupied ports are reported without stopping another process.

Ctrl+C stops processes started by that launcher; a reused API and PostgreSQL may remain running. `docker compose stop` stops this project's database without deleting its named volume. The `truescore` Compose project and ports are separate from SalesPulse.

### Separate processes

Run these in separate terminals from the project root:

```powershell
docker compose up -d --wait
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn harness.api:app --host 127.0.0.1 --port 8010
```

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/report.py --server.address 127.0.0.1 --server.port 8502
```

## Using the workbench

1. Open **New evaluation** and choose a fake adapter, prompt version and dataset.
2. Start a run, then inspect its saved replies and scoring reasons in **Run explorer**.
3. Compare a baseline and candidate in **Compare runs**.
4. Repeat changed cases to investigate variation. A single changed answer is not evidence of statistical significance.
5. Import reviewed synthetic or public cases through **Test cases**. Existing datasets are not overwritten.

Expected references are part of the benchmark. Fixing a genuine dataset issue requires a new case version; do not change an old reference merely to improve a score.

## CLI examples

```powershell
.\.venv\Scripts\python.exe -m harness.cli validate
.\.venv\Scripts\python.exe -m harness.cli run --model fake:v1 --prompt v1
.\.venv\Scripts\python.exe -m harness.cli run --model fake:v2 --prompt v1
.\.venv\Scripts\python.exe -m harness.cli list
.\.venv\Scripts\python.exe -m harness.cli run --stop-after 3
.\.venv\Scripts\python.exe -m harness.cli resume RUN_ID
.\.venv\Scripts\python.exe -m harness.cli compare BASELINE_ID CANDIDATE_ID
.\.venv\Scripts\python.exe -m harness.cli repeat RUN_ID --case-id fraction --repeats 3
.\.venv\Scripts\python.exe -m harness.cli rescore RUN_ID
.\.venv\Scripts\python.exe -m harness.cli export RUN_ID
```

Replace uppercase IDs with values from `list`. Exports are written to the ignored `exports` directory. Fake runs make no external model requests.

## Provider configuration and free usage

All settings are documented in [.env.example](../.env.example). Put actual credentials only in ignored `.env`; restart the local API after changing provider settings.

### OpenRouter

Set `OPENROUTER_API_KEY` privately. Only explicit `provider/model:free` IDs are accepted. There are no paid plugins or paid-model fallbacks. Each real run requires approval for its worst-case attempt count:

`selected cases × trials per case × (1 + allowed 429 retries)`

The dashboard displays that count. CLI real runs require `--allow-real` and an explicit `--call-budget`; real resumes need fresh approval. Only bounded HTTP 429 retries are automatic. Ambiguous network failures are not automatically resent.

The combined local safety cap is at most 50 real attempts per UTC day, with at least 3.1 seconds between reservations. Failed attempts count. These local records do not include usage by other applications. Verify current provider quotas and availability in the [OpenRouter documentation](https://openrouter.ai/docs/api_reference/limits).

### Direct Gemini

Create a key in [Google AI Studio](https://aistudio.google.com/apikey) using a **Free Tier project with billing disabled**. Set `GEMINI_API_KEY` privately and set `GEMINI_FREE_TIER_CONFIRMED=true` only after confirming that project status. The app cannot determine billing status from the key or automatically guarantee free use on a billed project.

The allowlist currently contains `gemini:gemini-3.8-flash` and `gemini:gemini-3.5-flash-lite`. Check [Google's pricing](https://aistudio.google.com/docs/pricing) before future use; model access and free-tier terms can change.

Direct Gemini runs require `max_retries=0`, explicit approval and a bounded attempt budget. The default local Gemini safety cap is 20 attempts per UTC day, with at least 6.1 seconds between reservations. The combined local cap also applies. These settings are not a claim about Google's quotas, which are project-scoped and use a midnight-Pacific daily reset.

The adapter uses the existing HTTPX dependency and the documented REST endpoint. Keys are sent in headers, not URLs. Only final text is retained from response parts. Gemini 3.8 ignores temperature controls under the current API, so that field is omitted; Flash-Lite receives the requested temperature.

## Reliability and data integrity

- Case snapshots and prompt hashes preserve what each experiment actually tested.
- Replies are committed before scoring, allowing recovery after a scorer interruption.
- Resume skips completed results and reuses saved replies.
- If a process dies after reservation but before saving a reply, the provider may already have received the request. The harness records the ambiguous outcome instead of silently resending it; use an explicitly approved repeat run to try again.
- API errors, scorer errors and wrong answers remain separate.
- Comparisons mark changed references as changed cases rather than regressions.
- Rescoring adds a revision without overwriting original scores or replies.

The API binds to loopback and applies host/origin checks. It is a single-user local application, without hosted authentication. Keep private data out of prompts: free-tier providers may retain submitted content.

## Measured verification

### Harness checks

| Check | Observed result |
| --- | --- |
| Unit, database and API suite | **51 tests passed** |
| Local API pipeline self-test | **8 checks passed** |
| Compilation and dependency checks | Passed |
| Fake-model demo | Both runs passed 17/20, with 2 improvements and 2 regressions |

The eight pipeline checks covered invalid scorer rejection, dataset persistence, correct-answer acceptance, wrong-answer rejection, regression detection, resume without a repeated attempt, additive rescoring and zero real model calls. See the saved [pipeline evidence](../eval/harness-selftest-7065b5d3-641c-4fd7-afd4-331509cd8dab.json).

Fixture outputs are deliberately authored to test the harness. Their pass rates are not real LLM quality measurements. The equal 17/20 totals demonstrate why aggregate scores alone can hide regressions; [demo evidence](../eval/demo-results.json) preserves the counts.

### Real provider observations

One synthetic probability question was used in these separately approved attempts. The reference was checked by two local enumerations: **1,908 / 27,216 = 53/756**.

| Provider/model | Observation | Classification |
| --- | --- | --- |
| OpenRouter Gemma 4 26B A4B free | HTTP 429; no answer | API error |
| Direct Gemini 3.8 Flash | HTTP 503; no answer | API error |
| Direct Gemini 3.5 Flash-Lite | Returned `11/324`, expected `53/756` | Incorrect answer; zero API errors |

These are individual observations, not a representative benchmark or a general model ranking. The original answers and scores were preserved. See the [Flash-Lite run evidence](../eval/gemini-dab8aa4f-f598-44ed-a9a2-82cafaf2a2db.json).

### Run checks yourself

```powershell
.\.venv\Scripts\python.exe scripts/test_all.py
.\.venv\Scripts\python.exe -m compileall -q src app scripts
.\.venv\Scripts\python.exe -m pip check
# With the local API running:
.\.venv\Scripts\python.exe scripts/check_dashboard.py
```

The test runner creates or reuses the separate `truescore_test` database. Tests use fixtures and HTTP mock transports, leaving the application database and real model quotas untouched. The dashboard checker renders the six workspace pages against the local API.

## Optional SalesPulse SQL integration

Set `SALESPULSE_PATH` to an existing SalesPulse checkout and `SALESPULSE_READONLY_URL` to its **salespulse_readonly** connection. The scorer reuses that project's virtual environment and SQL parser guard; no additional parser is installed in TrueScore.

Reference and generated queries must pass the existing guard. Execution uses the exact read-only role, a read-only transaction, a five-second timeout and a 200-row cap. Unordered comparison preserves duplicate counts; `ordered: true` also checks order.

The scorer is implemented, but the live SalesPulse connection was not verified in this environment. Missing or invalid configuration is a scorer error. Query-result equality on one database snapshot is not proof of equivalence on every possible dataset.

## Project layout

```text
src/harness/    Models, adapters, scorers, database, runner, comparison, API and CLI
app/report.py   Streamlit workbench
cases/          Synthetic datasets and optional SalesPulse cases
prompts/        Versioned prompts
sql/schema.sql Additive PostgreSQL schema
tests/          Unit and isolated database/API tests
scripts/        Setup, verification and integration helpers
eval/           Saved measured fixture and provider evidence
docs/           Official references
setup.ps1       First-time setup
start.ps1       Local process launcher
.env.example    Configuration template without credentials
```

## Design decisions and limits

- **PostgreSQL handles coordination:** transactions, uniqueness and advisory locks provide durable progress and budget reservations without Redis.
- **Adapters share one interface:** `ask(prompt: str) -> str` separates model access from the runner and scorers.
- **A successful request is not necessarily a correct answer:** the report distinguishes transport failures from scoring failures.
- **No exactly-once network guarantee:** ambiguous requests are reported rather than silently repeated.
- **Small datasets have limited scope:** 20 starter cases and one real challenge cannot establish broad capability or statistical significance.
- **Scorers check rules:** exact/regex/number checks do not prove general correctness. Regex definitions are trusted benchmark inputs with basic restrictions.
- **Pass-rate denominator is explicit:** the dashboard's pass/all-cases metric includes pending and error cases in its denominator.
- **Background tasks are local-process jobs:** interrupted jobs need explicit resume; there is no distributed durable worker service.
- **Future work:** broader reviewed datasets, repeated real-model comparisons, uncertainty estimates and an optional LLM judge calibrated against human marks. No judge-agreement results are claimed.
- **Known warning:** the installed Starlette TestClient emits an HTTPX deprecation warning; the current tests pass without adding an unplanned client library.

For an interview, walk through one case from validation to snapshot, attempt reservation, reply persistence, scoring and comparison. Explain why preserving evidence and separating errors matters more than presenting a favourable aggregate score.

Keep `.env`, `.local`, database backups and provider keys private. The checked-in schema, source, dependency declarations and synthetic evidence are sufficient to recreate the app; the local database volume is not part of the repository.

Official references are listed in [docs/SOURCES.md](../docs/SOURCES.md). [PLAN.md](../PLAN.md) preserves the original brief, while [PROGRESS.md](../PROGRESS.md) records implementation and verification history.
