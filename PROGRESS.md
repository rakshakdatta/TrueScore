# TrueScore progress

## Session: 27 December 2026

The user changed the working mode from phased tutoring to building the complete local project. Free-only models, no real calls without consent, local-only operation and the original stack still apply.

### Completed

- Verified Python 3.12.10, Git, Docker 29.9.3 and Compose v5.7.1. The engine worked outside the tool sandbox; SalesPulse was left running unchanged.
- Created isolated .venv, local-only Git, ignored secret configuration and a separate PostgreSQL 17 container on loopback port 5434.
- Python SELECT 1 passed.
- Implemented validated cases, fake and :free adapters, deterministic scorers, durable runs, recovery, quota controls, repeats, additive rescores, comparison, API and dashboard.
- Added 20 synthetic starter cases, two prompt versions and optional SalesPulse SQL cases.
- Created three measured fake demo runs, preserving their raw replies and case snapshots.
- 39 unit/database/API tests passed against a separate truescore_test database, including concurrent quota reservations and simultaneous-run exclusion.
- All six Streamlit pages rendered without exceptions. API health and dashboard HTTP 200 checks passed. Compilation and pip check passed.
- Real OpenRouter calls: zero. No API key was requested, printed or committed. No remote repository, push or deployment was created.

### Measured fixture evidence

Both fixture runs passed 17/20. Case comparison found 2 regressions, 2 improvements, 15 still passing and 1 still failing. These are intentionally authored fake outputs, not real-model benchmark claims.

### Learning notes

The README explains snapshots, adapter interfaces, scorer rules, durable receipts, advisory locks, honest error denominators and case-level comparison. Learner understanding has not been assessed; do not claim the user has mastered these topics merely because the app was built.

### Remaining and next step

- Open the local dashboard and inspect a regressed case alongside its reference.
- Optional SalesPulse SQL scorer is implemented. A live check was attempted but its existing read-only connection could not be verified; no SalesPulse role or data was changed. Configure the connection before using that dataset.
- Real model/prompt comparison requires a current :free model ID, a privately configured key, an explicit call count and user consent before any request.
- Optional human-calibrated LLM judge is not implemented.
- Current TestClient emits a deprecation warning for HTTPX. Tests pass; no extra library was added.
- Read this file before continuing a later session. Preserve data and original scores.

### Final launcher check

The single-command start.ps1 launcher started the database, API and dashboard successfully. Both local HTTP services returned 200 after restart. Local Git has no remote and nothing has been committed or pushed.

Measured fixture evidence was saved in eval/demo-results.json. The app database's real-attempt count was checked and is zero. The optional connect_salespulse.py diagnostic failed safely without configuring credentials or changing SalesPulse data; do not report that live integration as verified.

### Launcher reuse fix

The user reran start.ps1 while the verification instance was still running and received the occupied-port error. Updated the launcher to recognise a healthy TrueScore API and Streamlit dashboard, print their URLs and return successfully without duplicating or stopping processes. It also supports reusing a healthy API when starting a missing dashboard, checks fresh API readiness and preserves unrelated listeners.

Verified the reported case in Windows PowerShell 5.1: rerunning the updated launcher printed "TrueScore is already running. No second copy was started." and exited with code 0. No data, dependencies, real model calls or Git remotes were changed.

### OpenRouter key setup
The user requested help creating a new free-use OpenRouter key before testing. Verified the official key-settings link and authentication documentation. No model requests were made. Next: the user saves their new key privately in .env; obtain approval for an exact real-call budget before testing. Never display the key or send it in chat.


### First real test prepared
Confirmed only that the saved OpenRouter key is present; its value was not displayed. App-database real-attempt count remains zero. Proposed test: one synthetic multiply case using google/gemma-4-26b-a4b-it:free, with zero retries and an attempt budget of one. Waiting for the user's explicit approval before making that request.


### First real difficult-question test
The user requested a harder question in place of the proposed multiplication smoke test, authorizing the same one-attempt budget. Verified the reference by two local enumerations before execution. Model: google/gemma-4-26b-a4b-it:free. No retries or paid fallback. Run: 5c455ae4-4622-4210-892f-c1aff104e8cf. Outcome: 0/1 passed, 1 errors. Saved measured evidence to eval\openrouter-5c455ae4-4622-4210-892f-c1aff104e8cf.json. No key was printed.

### Direct Gemini adapter prepared
User approved switching the test provider to direct Google Gemini. Checked current official pricing, key setup, generateContent REST and quota documentation. Added allowlisted Gemini 3.8 Flash and 3.5 Flash-Lite adapters using existing HTTPX, with no extra dependency. Key presence was verified without displaying its value. GEMINI_FREE_TIER_CONFIRMED remains false until the user confirms an unbilled Free Tier project. Added one-attempt/no-retry policy, final-text-only parsing, secret redaction, local Gemini safety caps and dashboard selection. All 51 mocked/unit/database/API tests passed; compilation and pip check passed. No real Gemini request was made. Next: confirm Free Tier with billing disabled, approve exactly one difficult-question request, then restart the API to load current settings and execute the bounded test.


### Approved real Gemini test
User confirmed a Google Free Tier project with billing disabled and approved exactly one real request. Saved that confirmation privately without exposing the key. Model: gemini:gemini-3.8-flash. Rechecked the unchanged hard-case reference using two local enumerations. Run: 3bcfc6ee-2442-42e7-8ebe-8c98d1988f4c. Outcome: 0/1 passed, 1 errors. No automatic retry or paid fallback. Saved measured evidence to eval\gemini-3bcfc6ee-2442-42e7-8ebe-8c98d1988f4c.json. This approval is recorded to prevent accidental duplicate execution.

The first approved Gemini request returned HTTP 503 (service unavailable), with no model reply. It was preserved as an API error, not an incorrect answer. The approved one-attempt budget is exhausted; do not retry without fresh approval. Refreshed only the identified local TrueScore API process and verified that the dashboard configuration now reports the Gemini key present and Free Tier confirmation loaded. No extra model request was made during refresh.


### Approved Gemini Flash-Lite test
The user approved exactly one request using Gemini 3.5 Flash-Lite after the Gemini 3.8 service error. Reused the prior run's frozen case and prompt; expected answer was independently checked again. Run: dab8aa4f-f598-44ed-a9a2-82cafaf2a2db. Outcome: 0/1 passed, 0 errors. No automatic retry, paid fallback, score edit or secret exposure. Saved evidence to eval\gemini-dab8aa4f-f598-44ed-a9a2-82cafaf2a2db.json. Approval is recorded to prevent duplicate execution.

The Flash-Lite call completed successfully at the API level but its final answer was 11/324, which differs from the independently verified 53/756. Kept the original reference and recorded a failed answer rather than modifying any test or score. Usage metadata reported 124 prompt tokens and 6 completion tokens. This illustrates the distinction between provider availability, successful transport and answer correctness. No additional model requests were made.


### TrueScore pipeline test with a new question
Clarified that TrueScore is an evaluation harness, not a trained LLM. Used a new conditional-probability question with locally enumerated reference 6/8 = 0.75. Existing deterministic fraction fixtures intentionally returned 0.75 and 0.74. Verified through the real local API: invalid scorer rejection, dataset saving, correct pass, incorrect fail, regression comparison, no repeated attempt on resume and additive rescore without changing original evidence. All 8 checks passed; zero real model requests. Run IDs: 7065b5d3-641c-4fd7-afd4-331509cd8dab, 019ec35b-c48d-49b4-b042-880152f6da60. Evidence: eval\harness-selftest-7065b5d3-641c-4fd7-afd4-331509cd8dab.json. These are controlled harness checks, not model capability measurements.

### GitHub README prepared
User requested a GitHub-ready README and a single upload command, explicitly reserving all commit/push actions for themselves. Rewrote README around the final features, local setup, architecture, real measured results, fixture checks and limitations. Validated local links and scanned upload-candidate paths for common key/private-key patterns without displaying secrets. .env, .venv, .local and exports remain ignored. No files were staged, committed or pushed, and no remote repository was created. GitHub code publication is now user-authorized via a command they will run; application hosting/deployment remains out of scope.


### README presentation refresh
User requested a better GitHub README. Confirmed GitHub and local README hashes matched before editing. Replaced the long front page with a centered project header, stack badges, actual local dashboard screenshots, concise features, quick start, architecture and verification summary. Preserved the prior detailed content in docs/TECHNICAL-GUIDE.md and fixed its relative links. Captured overview and fixture comparison without starting runs or changing data. Validated all local links and anchors. No model calls, staging, commits or pushes were performed; publication remains for the user.
