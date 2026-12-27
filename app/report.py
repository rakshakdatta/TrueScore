"""TrueScore's local experiment workbench. Never reads or displays an API key."""
from html import escape
import json
from pathlib import Path
import sys

import httpx
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from harness.config import ROOT

st.set_page_config(page_title="TrueScore · Evaluation workbench", page_icon="◈", layout="wide", initial_sidebar_state="expanded")
st.markdown("""<style>
.stApp {background:#f7f8fc} .block-container{max-width:1380px;padding-top:2.2rem}
[data-testid="stSidebar"]{background:#121d35} [data-testid="stSidebar"] *{color:#e3e9f6}
[data-testid="stSidebar"] hr{border-color:#34405b}
h1,h2,h3{letter-spacing:-.04em} h1{font-size:2.5rem!important}
.eyebrow{font-size:11px;font-weight:700;letter-spacing:.18em;color:#6a7590;text-transform:uppercase}
.hero{padding:30px 34px;border-radius:18px;background:linear-gradient(110deg,#18284c,#31386b);color:white;margin:12px 0 26px}
.hero h2{color:white!important;margin:8px 0;font-size:32px}.hero p{color:#d1daf0;max-width:720px}
.pill{display:inline-block;font-size:11px;padding:5px 10px;background:#e9e6ff;color:#5541b8;border-radius:30px;font-weight:700}
[data-testid="stMetric"]{background:white;border:1px solid #e5e8f0;padding:20px;border-radius:14px}
[data-testid="stMetricLabel"]{color:#6a7590} [data-testid="stMetricValue"]{font-size:30px}
.stButton>button{border-radius:9px} [data-testid="stVerticalBlockBorderWrapper"]{border-radius:14px}
div[data-testid="stAlert"]{border-radius:12px}
</style>""", unsafe_allow_html=True)


def api(path, method="GET", body=None):
    try:
        # Fixed loopback API; user input cannot select a remote server.
        response = httpx.request(method, f"http://127.0.0.1:8010{path}", json=body, timeout=15)
        if response.is_error:
            try:
                detail = response.json().get("detail", "Request failed.")
            except ValueError:
                detail = "API request failed."
            raise ValueError(str(detail))
        return response.json()
    except httpx.HTTPError:
        raise ValueError("Cannot reach the local API. Start the app with start.ps1.") from None


def action(path, body=None):
    try:
        return api(path, "POST", body or {})
    except ValueError as error:
        st.error(str(error))
        return None


with st.sidebar:
    st.markdown("## ◈ TrueScore")
    st.caption("THE EVALUATION WORKBENCH")
    st.divider()
    page = st.radio("Workspace", ["Overview", "New evaluation", "Run explorer", "Compare runs", "Test cases", "How it works"], label_visibility="collapsed")
    st.divider()
    st.markdown("**Local by design**")
    st.caption("Fake models by default. Optional OpenRouter or direct Gemini Free Tier. No paid fallback.")
    st.markdown("[API reference ↗](http://127.0.0.1:8010/docs)")
    if st.button("Refresh workspace", width="stretch"):
        st.rerun()

try:
    runs = api("/runs")
    config = api("/config")
except ValueError as error:
    st.title("Your local workbench")
    st.info(str(error))
    st.code(".\\start.ps1", language="powershell")
    st.stop()

st.markdown('<div class="eyebrow">TRUESCORE / EXPERIMENTS</div>', unsafe_allow_html=True)
names = {run["id"]: f"{run['name']} · {run['model']} · {run['id'][:8]}" for run in runs}
quota = config["quota"]


def select_run(label, key, index=0):
    return st.selectbox(label, list(names), format_func=lambda value: names[value], key=key, index=min(index, len(names)-1))


if page == "Overview":
    st.title("Know what changed.")
    st.markdown("Measure replies, inspect failures, and catch regressions before changing a prompt.")
    st.markdown('<div class="hero"><span class="pill">EVIDENCE OVER GUESSWORK</span><h2>Every answer has a paper trail.</h2><p>Frozen test cases. Saved replies. Clear comparisons. Explore the fixture runs, then bring your own synthetic cases when you are ready.</p></div>', unsafe_allow_html=True)
    a,b,c,d = st.columns(4)
    a.metric("Saved runs", len(runs))
    b.metric("Cases in starter suite", 20)
    c.metric("Real attempts today", quota["used"])
    d.metric("Local daily allowance left", quota["remaining"])
    st.caption("Demo scores are deterministic fixture results, not measurements of real LLM quality.")
    st.subheader("Recent evaluations")
    table = [{"Run": r["name"], "Model": r["model"], "Status": r["status"], "Processed": f"{r['processed']}/{r['total']}",
              "Passed": r["passed"], "Errors": r["errors"], "Pass / all cases": f"{r['passed']/r['total']:.0%}" if r["total"] else "—"} for r in runs]
    st.dataframe(table, hide_index=True, width="stretch")
    with st.expander("What should I try first?"):
        st.write("Compare Baseline fixture with Candidate fixture. Open a regressed case, read both replies and the expected answer, then repeat it. The fake adapter stays deterministic; real models may vary.")

elif page == "New evaluation":
    st.title("A controlled experiment.")
    st.write("Choose one model, a fixed prompt and a dataset. Each run keeps its own evidence.")
    left,right = st.columns([2,1], gap="large")
    datasets = api("/datasets")
    with left, st.container(border=True):
        name = st.text_input("Run name", "My evaluation", max_chars=100)
        mode = st.radio("Adapter", ["Fake model · no network calls", "OpenRouter · approved free calls", "Gemini · direct Free Tier"], horizontal=True)
        gemini = mode.startswith("Gemini")
        real = not mode.startswith("Fake")
        provider_ready = True
        provider_remaining = quota["remaining"]
        if gemini:
            model = st.selectbox("Google model",config.get("gemini_models",["gemini:gemini-3.8-flash","gemini:gemini-3.5-flash-lite"]))
            provider_ready = config.get("has_gemini_key",False) and config.get("gemini_free_tier_confirmed",False)
            provider_remaining = min(provider_remaining,config.get("gemini_quota",{}).get("remaining",0))
            st.caption("Requires your Google AI Studio project to be Free Tier with billing disabled. Google quotas may be lower than this app's local cap.")
        elif real:
            model = st.text_input("Exact provider/model:free ID", placeholder="Copy a current :free model ID from OpenRouter")
            provider_ready = config["has_openrouter_key"]
        else:
            model = st.selectbox("Fixture", ["fake:v1", "fake:v2"])
        dataset = st.selectbox("Dataset", [entry["file"] for entry in datasets])
        cases = api(f"/cases?file={dataset}")
        selected = st.multiselect("Cases (leave empty for the whole dataset)", [case["id"] for case in cases])
        prompt = st.selectbox("Prompt version", ["v1", "v2"])
        with st.expander("Read the frozen prompt"):
            st.code((ROOT / "prompts" / f"{prompt}.txt").read_text(encoding="utf-8"), language=None)
        repeats = st.number_input("Trials per case", min_value=1, max_value=5, value=1)
        retries = st.selectbox("429 retries per real call", [0,1,2], index=1) if real and not gemini else 0
        count = len(selected or cases) * repeats
        worst = count * (retries+1) if real else 0
        consent = False
        if real:
            st.warning(f"Up to {worst} real attempts. Failed requests count too. Gemini has no automatic retries; OpenRouter accepts only :free IDs.")
            consent = st.checkbox(f"I approve up to {worst} real attempts for this run.")
            if not provider_ready:
                st.info("Configure this provider privately in .env and restart the API. For Gemini, also confirm a Free Tier project with billing disabled. Do not paste keys here.")
        if st.button("Start evaluation →", type="primary", width="stretch",
                     disabled=real and (not consent or not provider_ready or worst>provider_remaining or worst>50)):
            result = action("/runs", {"name":name,"model":model,"prompt":prompt,"cases_file":dataset,
                "case_ids":selected,"repeats":repeats,"max_retries":retries,"allow_real":consent,"call_budget":worst})
            if result:
                st.success(f"Queued {result['id']}. Open Run explorer and refresh to inspect it.")
    with right:
        st.markdown("### Run checklist")
        st.write("**1. Fixed inputs**\n\nCases and prompt text are snapshotted before execution.")
        st.write("**2. Durable replies**\n\nEvery received reply is committed before scoring.")
        st.write("**3. Honest outcomes**\n\nErrors are tracked separately from incorrect answers.")
        st.metric("Planned case evaluations", count)
        st.metric("Maximum real attempts", worst)

elif page == "Run explorer":
    st.title("Behind every score.")
    if not runs:
        st.info("Create an evaluation first.")
        st.stop()
    chosen = select_run("Evaluation", "explore")
    detail = api(f"/runs/{chosen}")
    st.caption(f"{detail['status'].upper()} · {detail['model']} · {detail['created_at']}")
    a,b,c,d = st.columns(4)
    a.metric("Passed / all cases", f"{detail['passed']}/{detail['total']}")
    b.metric("Processed", detail["processed"])
    c.metric("Errors", detail["errors"])
    d.metric("Mean processing latency", f"{detail['latency_ms'] or 0:.1f} ms")
    if detail["last_error"]:
        st.warning(detail["last_error"])
    choice = st.selectbox("Show", ["All", "Incorrect", "Errors", "Passed", "Pending"])
    for item in detail["results"]:
        state = "Pending" if item["result_id"] is None else "Errors" if item["error_kind"] else "Passed" if item["passed"] else "Incorrect"
        if choice != "All" and state != choice:
            continue
        with st.expander(f"{state} · {item['case_id']} · trial {item['trial']}"):
            st.write(item["content"]["question"])
            left,right = st.columns(2)
            left.caption("EXPECTED / SCORER REFERENCE")
            left.code(item["content"]["expected"], language=None)
            right.caption("RAW REPLY")
            right.code(item["raw_reply"] or "No reply recorded", language=None)
            st.caption(f"Scorer: {item['content']['scorer']} · {item['reason'] or ''}")
            if item["error"]:
                st.error(item["error"])
    with st.expander("Reproducibility and recovery"):
        st.json({key: detail[key] for key in ("id","prompt_hash","dataset_hash","settings")})
        st.code(detail["prompt_text"], language=None)
        if detail["model"].startswith("fake:") and detail["status"] in ("paused","failed","running","queued"):
            if st.button("Resume saved fake run"):
                if action(f"/runs/{chosen}/resume"):
                    st.success("Resume requested. Refresh to inspect progress.")
        if st.button("Create rescore revision · zero model calls"):
            revision = action(f"/runs/{chosen}/rescore")
            if revision:
                st.json(revision)
        st.download_button("Download run evidence", json.dumps(detail, indent=2), file_name=f"run-{chosen}.json", mime="application/json")

elif page == "Compare runs":
    st.title("Spot the regression.")
    if len(runs) < 2:
        st.info("Create two runs to compare.")
        st.stop()
    left,right = st.columns(2)
    with left:
        baseline = select_run("Baseline", "baseline", len(runs)-1)
    with right:
        candidate = select_run("Candidate", "candidate", max(0,len(runs)-2))
    if baseline == candidate:
        st.info("Choose two different runs.")
        st.stop()
    comparison = api(f"/compare?baseline={baseline}&candidate={candidate}")
    counts = comparison["counts"]
    a,b,c,d = st.columns(4)
    a.metric("Regressed", counts.get("regressed",0))
    b.metric("Improved", counts.get("improved",0))
    c.metric("Still passing", counts.get("still_passing",0))
    d.metric("Still failing", counts.get("still_failing",0))
    st.caption(comparison["note"])
    if comparison["is_fake"]:
        st.info("Fixture comparison: these changes were intentionally authored to test the harness, not measured from real LLMs.")
    labels = st.multiselect("Filter outcomes", sorted(counts), default=sorted(counts))
    changed = []
    for row in comparison["cases"]:
        if row["label"] in ("regressed","improved"):
            changed.append(row["case_id"])
        if row["label"] not in labels:
            continue
        with st.expander(f"{row['label'].replace('_',' ').title()} · {row['case_id']}"):
            item = row["candidate"] or row["baseline"]
            st.write(item["question"])
            st.caption(f"Expected: {item['expected']}")
            a,b = st.columns(2)
            for col,key in ((a,"baseline"),(b,"candidate")):
                col.markdown(f"**{key.title()}**")
                entry = row[key]
                col.code("\n\n".join(reply or "No reply" for reply in entry["replies"]) if entry else "Missing", language=None)
    if changed:
        st.subheader("Check whether changes repeat")
        st.caption("Repeat frozen cases in a new run. Original evidence stays unchanged.")
        for run_id,label in ((baseline,"baseline"),(candidate,"candidate")):
            if next(r for r in runs if r["id"]==run_id)["model"].startswith("fake:"):
                if st.button(f"Repeat {label} changed cases ×3", key=f"repeat-{label}"):
                    result = action(f"/runs/{run_id}/repeat", {"case_ids":changed,"repeats":3})
                    if result:
                        st.success(f"Created repeat run {result['id']}.")
    st.download_button("Download comparison", json.dumps(comparison, indent=2), "comparison.json", mime="application/json")

elif page == "Test cases":
    st.title("A benchmark you can inspect.")
    st.write("Use made-up or public data only. Never put private customer information into model prompts.")
    datasets = api("/datasets")
    file = st.selectbox("Dataset", [entry["file"] for entry in datasets])
    cases = api(f"/cases?file={file}")
    st.dataframe([{**case,"tags":", ".join(case["tags"])} for case in cases], hide_index=True, width="stretch")
    st.download_button("Download cases", json.dumps(cases, indent=2), file, mime="application/json")
    with st.expander("Add a validated dataset"):
        st.caption("New files only. Existing datasets are not overwritten.")
        uploaded = st.file_uploader("JSON list of cases", type="json")
        filename = st.text_input("Save as", "my-cases.json")
        if st.button("Validate and save", disabled=uploaded is None):
            try:
                content = json.loads(uploaded.getvalue())
                result = action("/datasets", {"name":filename,"cases":content})
                if result:
                    st.success(f"Saved {result['count']} validated cases.")
            except (ValueError, TypeError):
                st.error("Upload a valid JSON list.")

else:
    st.title("Understand the whole pipeline.")
    st.markdown("**Cases → Adapter → Saved reply → Scorer → Comparison → Report**")
    topics = {
        "Why a fake model?": "Fixed replies let us test recovery, scoring and comparison without network costs. Deliberately authored fixture changes exercise regressions; they are never presented as LLM benchmark results.",
        "What makes a run reproducible?": "Each run saves the prompt text, configuration, case content hashes and raw replies. Changing a source case later cannot rewrite an older experiment.",
        "What does a score mean?": "Exact and contains checks are string rules; regex matches the full reply; number uses an absolute tolerance. Passing the rule does not prove a model is generally correct. The starter suite has only 20 examples.",
        "How does resume work?": "Every attempt is reserved first. A received reply is committed before scoring. Resume skips saved results and recovers saved replies. An ambiguous interrupted request is reported as an error instead of being silently sent twice.",
        "Why separate errors?": "An unavailable API is different from an incorrect answer. The report shows errors explicitly. Pass/all-cases is conservative; error cases are not called still failing during comparison.",
        "What protects the budget?": "OpenRouter permits only :free IDs. Direct Gemini permits a small allowlist and requires confirmation of a Free Tier project with billing disabled. Each real run needs an explicit attempt budget. PostgreSQL serialises reservations. Other apps can consume shared provider quota.",
        "How is SQL scored?": "The optional SalesPulse scorer uses that project's existing SQL guard and its exact read-only role, inside a read-only transaction with a timeout and row cap. Missing configuration is a scorer error, never a fabricated score.",
        "What are the limits?": "Background tasks run in one local API process, not a durable distributed job service. Restarted jobs need explicit resume. Real model comparisons, an LLM judge calibrated against human labels, and statistical significance are not claimed without measured evidence.",
    }
    for title,text in topics.items():
        with st.expander(title):
            st.write(text)
    st.caption(f"Real requests recorded today: {quota['used']}. No key is displayed by this app.")
