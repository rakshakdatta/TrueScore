<h1 align="center">TrueScore</h1>

<p align="center"><strong>Reproducible LLM evaluation. Clear comparisons. Evidence behind every score.</strong></p>

<p align="center">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="Streamlit" src="https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white">
  <img alt="PostgreSQL 17" src="https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#testing">Testing</a> ·
  <a href="docs/TECHNICAL-GUIDE.md">Technical guide</a>
</p>

TrueScore is a local workbench for evaluating model responses and comparing prompt changes. Run a fixed dataset, inspect each answer, and see which cases improved or regressed—all with the original inputs and replies preserved.

![TrueScore dashboard with experiment overview and saved runs](docs/screenshots/overview.jpg)

*Actual local dashboard using synthetic test data.*

## Why TrueScore?

An overall score can stay the same while individual answers get worse. TrueScore keeps the evidence for each run and compares outcomes case by case, making those changes visible.

The included controlled demo shows this directly:

| Baseline | Candidate | Improved | Regressed |
| --- | --- | --- | --- |
| 17 / 20 | 17 / 20 | 2 cases | 2 cases |

These are deterministic fixture results used to verify the evaluation pipeline, not measurements of real model quality.

<details>
<summary><strong>See the comparison screen</strong></summary>

![TrueScore comparison showing improvements, regressions and unchanged outcomes](docs/screenshots/comparison.jpg)

</details>

## Features

| Capability | What it provides |
| --- | --- |
| **Dataset validation** | JSON import, duplicate-ID checks, scorer validation and a 20-case starter suite. |
| **Flexible model adapters** | Deterministic fake replies, OpenRouter free models and direct Gemini Free Tier access. |
| **Deterministic scoring** | Exact match, substring, full regex and numeric tolerance. |
| **Reproducible runs** | Saved case versions, prompt text, settings, hashes and raw replies. |
| **Recovery and rescoring** | Resume saved work and create score revisions without overwriting original evidence. |
| **Regression analysis** | Compare cases, inspect replies side by side and repeat selected cases. |
| **Explicit error handling** | Distinguish incorrect answers from API failures and scorer errors. |
| **Local controls** | Approved real-call budgets, persistent attempt counts and JSON evidence exports. |

## Quick start

**Requirements:** Python 3.12, Git, and Docker Desktop running Linux containers. The launcher is tested on Windows PowerShell 5.1.

```powershell
git clone https://github.com/rakshakdatta/TrueScore.git
cd TrueScore
powershell -ExecutionPolicy Bypass -File .\setup.ps1
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Open **[the dashboard](http://127.0.0.1:8502)**. Setup prepares the virtual environment, PostgreSQL schema and demo runs. **No API key is needed to try the fake-model workflow.**

| Service | Address |
| --- | --- |
| Dashboard | `http://127.0.0.1:8502` |
| API documentation | `http://127.0.0.1:8010/docs` |
| PostgreSQL | `127.0.0.1:5434` |

For subsequent sessions, run `start.ps1`. It recognises a healthy existing instance. Ctrl+C stops processes started by that launcher; `docker compose stop` stops the database while preserving its volume.

### Try your first comparison

1. Open **Compare runs**.
2. Choose **Baseline fixture** and **Candidate fixture**.
3. Expand a changed case to inspect the expected answer and both replies.
4. Use **New evaluation** for your own dataset or prompt comparison.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit dashboard] --> API[FastAPI]
    API --> Runner[Evaluation runner]
    CLI[CLI] --> Runner
    Runner --> Adapter[Model adapter]
    Runner --> Scorers[Scoring rules]
    Runner --> DB[(PostgreSQL)]
    DB --> Compare[Run comparison]
    Compare --> API
```

**Validate → snapshot → generate → persist → score → compare.**

Pydantic validates inputs. The runner freezes the experiment configuration and saves each received reply before scoring. PostgreSQL transactions, uniqueness constraints and advisory locks coordinate execution and budgets. Comparisons use matching case snapshots, so an edited reference is identified as a changed test.

## Model configuration

Keep credentials in the ignored `.env` file. [.env.example](.env.example) lists the settings.

| Adapter | Configuration |
| --- | --- |
| **Fake** | Works immediately; no external model calls. |
| **OpenRouter** | `OPENROUTER_API_KEY`; only explicit model IDs ending in `:free`. |
| **Direct Gemini** | `GEMINI_API_KEY` and `GEMINI_FREE_TIER_CONFIRMED=true`, after confirming a Free Tier project with billing disabled. |

Real runs require explicit approval and an attempt budget. Free access depends on provider eligibility, availability and quotas; the app does not enable billing or use paid-model fallbacks. Restart the API after changing provider configuration.

Provider setup, supported model IDs, quota controls and CLI examples are in the [technical guide](docs/TECHNICAL-GUIDE.md#provider-configuration-and-free-usage).

## Testing

```powershell
.\.venv\Scripts\python.exe scripts/test_all.py
```

**Last verified locally: 51 automated tests and 8 API pipeline checks passed.**

Coverage includes input validation, scoring edge cases, adapter contracts, secret redaction, budget enforcement, concurrent reservations, reply recovery, resume behaviour and case comparisons. The test suite uses a separate `truescore_test` database and mocked model responses.

The additional pipeline check verified correct-answer acceptance, wrong-answer rejection, regression detection, persistence and additive rescoring through the local API with **zero real model calls**. [View its saved evidence](eval/harness-selftest-7065b5d3-641c-4fd7-afd4-331509cd8dab.json).

## Project structure

```text
src/harness/   Models, adapters, scoring, database, runner, API and CLI
app/           Streamlit dashboard
cases/         Synthetic evaluation datasets
prompts/       Versioned prompts
sql/           Database schema
tests/         Unit, database and API tests
scripts/       Setup and verification helpers
eval/          Saved measurement evidence
docs/          Screenshots, technical guide and references
```

## Scope

TrueScore is a single-user local application. It does not include hosted authentication or a distributed job service. Ambiguous interrupted requests are recorded rather than silently resent; exactly-once network execution is not guaranteed.

The optional SalesPulse SQL scorer requires a separate read-only setup, and its live connection remains unverified. An LLM judge and broader repeated-model benchmarks are future work. Detailed limitations and the individual real-provider observations are preserved in the [technical guide](docs/TECHNICAL-GUIDE.md#real-provider-observations).

---

**Further reading:** [Technical guide](docs/TECHNICAL-GUIDE.md) · [Measurement evidence](eval/) · [Official references](docs/SOURCES.md)
