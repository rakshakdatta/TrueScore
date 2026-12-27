"""Create frozen experiments, execute once, recover replies, and rescore additively."""
import time
from uuid import uuid4

from psycopg.types.json import Jsonb

from harness.adapters import FakeAdapter, ModelError, OpenRouterAdapter, GeminiAdapter
from harness.config import ROOT, safe_error
from harness.db import BudgetExceeded, Store
from harness.models import Case, RunRequest, load_cases
from harness.scorers import SCORER_VERSION, score_reply


def prepare_run(store: Store, request: RunRequest) -> str:
    cases = load_cases(ROOT / "cases" / request.cases_file)
    if request.case_ids:
        wanted = set(request.case_ids)
        if not wanted <= {case.id for case in cases}:
            raise ValueError("Unknown case ID in selection.")
        cases = [case for case in cases if case.id in wanted]
    prompt = (ROOT / "prompts" / f"{request.prompt}.txt").read_text(encoding="utf-8")
    return store.create_run(request, cases, prompt)


def execute_run(store: Store, run_id: str, stop_after: int | None = None, adapter=None):
    """stop_after allows an intentional local pause; received results are never repeated."""
    with store.run_lock(run_id):
        run = store.get_run(run_id)
        config = RunRequest.model_validate(run["settings"])
        store.set_status(run_id, "running")
        processed = 0
        try:
            for item in store.items(run_id):
                if item["result_id"] is not None:
                    continue
                if stop_after is not None and processed >= stop_after:
                    store.set_status(run_id, "paused", "Intentionally paused; saved replies can be resumed.")
                    return
                case = Case.model_validate(item["content"])
                previous = store.last_attempt(run_id, case.id, item["trial"])
                start = time.perf_counter()
                reply, usage = None, {}
                if previous and previous["state"] == "received":
                    reply, usage = previous["raw_reply"], previous["usage"]
                elif previous:
                    # An unfinished request may have reached the provider: do not silently send it twice.
                    store.save_result(run_id, item, error="Previous attempt was unsuccessful or interrupted; create an explicit repeat run to try again.",
                                      kind="interrupted" if previous["state"] == "reserved" else "api")
                    processed += 1
                    continue
                if reply is None:
                    reserve = lambda: store.reserve(run_id, case.id, item["trial"], run["model"])
                    if run["model"].startswith("fake:"):
                        model = adapter or FakeAdapter(run["model"])
                        attempt = reserve()
                    elif run["model"].startswith("gemini:"):
                        model = GeminiAdapter(run["model"],store.config.gemini_key,reserve,store.finish_attempt,
                                              store.config.gemini_free_tier_confirmed,config.temperature,config.max_tokens)
                        attempt = None
                    else:
                        model = OpenRouterAdapter(run["model"], store.config.api_key, reserve, store.finish_attempt,
                                                  config.temperature, config.max_tokens, config.max_retries)
                        attempt = None
                    text = f"{run['prompt_text']}\n\n[case:{case.id}]\n{case.question}"
                    try:
                        reply = model.ask(text)
                        usage = model.usage
                        if attempt is not None:
                            store.finish_attempt(attempt, reply=reply, usage=usage)
                    except BudgetExceeded:
                        raise
                    except Exception as error:
                        message = safe_error(error)
                        if attempt is not None:
                            store.finish_attempt(attempt, error=message)
                        store.save_result(run_id, item, error=message, kind="api", latency=(time.perf_counter()-start)*1000)
                        processed += 1
                        continue
                try:
                    scored = score_reply(case, reply, store.config)
                    store.save_result(run_id, item, reply, scored, latency=(time.perf_counter()-start)*1000, usage=usage)
                except Exception as error:
                    store.save_result(run_id, item, reply=reply, error=safe_error(error), kind="scorer", usage=usage)
                processed += 1
            store.set_status(run_id, "completed")
        except BudgetExceeded as error:
            store.set_status(run_id, "paused", safe_error(error))
        except (KeyboardInterrupt, SystemExit):
            store.set_status(run_id, "paused", "Interrupted; resume will reuse saved replies.")
            raise
        except Exception as error:
            store.set_status(run_id, "failed", safe_error(error))
            raise


def repeat_run(store: Store, run_id: str, case_ids: list[str], repeats=3, allow_real=False, call_budget=0):
    original = store.get_run(run_id)
    originals = {item["case_id"]: Case.model_validate(item["content"]) for item in store.items(run_id)}
    if not set(case_ids) <= originals.keys():
        raise ValueError("Repeat selection includes an unknown case.")
    request = RunRequest.model_validate({**original["settings"], "name": f"Repeat: {original['name']}"[:100],
        "case_ids": case_ids, "repeats": repeats, "allow_real": allow_real, "call_budget": call_budget})
    return store.create_run(request, [originals[key] for key in dict.fromkeys(case_ids)], original["prompt_text"], parent=run_id)


def rescore_run(store: Store, run_id: str):
    store.get_run(run_id)
    scores = []
    for item in store.items(run_id):
        if item["raw_reply"] is None:
            continue
        try:
            result = score_reply(Case.model_validate(item["content"]), item["raw_reply"], store.config).model_dump()
        except Exception as error:
            result = {"error": safe_error(error)}
        scores.append({"case_id": item["case_id"], "trial": item["trial"], **result})
    revision = str(uuid4())
    store.execute("INSERT INTO score_revisions(id,run_id,scorer_version,scores) VALUES(%s,%s,%s,%s)",
                  (revision, run_id, SCORER_VERSION, Jsonb(scores)))
    return {"revision_id": revision, "scorer_version": SCORER_VERSION, "scores": scores,
            "note": "Original raw replies and scores are unchanged."}

