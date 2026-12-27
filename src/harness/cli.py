"""Local command-line entry points. Real calls always need explicit flags."""
import argparse
import json
from pathlib import Path
import sys

from psycopg.types.json import Jsonb

from harness.config import ROOT, safe_error
from harness.db import Store
from harness.models import RunRequest, load_cases
from harness.runner import execute_run, prepare_run, repeat_run, rescore_run
from harness.compare import compare_runs


def demo(store):
    old = store.query("SELECT value FROM app_meta WHERE key='demo'")
    if old:
        return old[0]["value"]
    ids = []
    for name, model, prompt in [("Baseline fixture", "fake:v1", "v1"), ("Candidate fixture", "fake:v2", "v1"), ("Prompt v2 fixture", "fake:v1", "v2")]:
        run_id = prepare_run(store, RunRequest(name=name, model=model, prompt=prompt))
        execute_run(store, run_id)
        ids.append(run_id)
    evidence = {"baseline": ids[0], "candidate": ids[1], "prompt_v2": ids[2],
                "comparison": compare_runs(store, ids[0], ids[1])["counts"], "real_model_calls": 0,
                "warning": "Deterministic fixtures exercise the pipeline. These are not real model benchmarks."}
    store.execute("INSERT INTO app_meta(key,value) VALUES('demo',%s) ON CONFLICT DO NOTHING", (Jsonb(evidence),))
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description="TrueScore local LLM evaluation")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("init-db", "check", "demo", "list", "quota"):
        sub.add_parser(command)
    validate = sub.add_parser("validate")
    validate.add_argument("file", nargs="?", default="cases/cases.json")
    run = sub.add_parser("run")
    run.add_argument("--model", default="fake:v1")
    run.add_argument("--prompt", choices=["v1", "v2"], default="v1")
    run.add_argument("--name", default="CLI evaluation")
    run.add_argument("--cases", default="cases.json")
    run.add_argument("--case-id", action="append", default=[])
    run.add_argument("--repeats", type=int, default=1)
    run.add_argument("--stop-after", type=int)
    for name in ("resume", "rescore", "show", "export", "repeat"):
        child = sub.add_parser(name)
        child.add_argument("id")
        if name in ("resume", "repeat"):
            child.add_argument("--allow-real", action="store_true")
            child.add_argument("--call-budget", type=int, default=0)
        if name == "repeat":
            child.add_argument("--case-id", action="append", required=True)
            child.add_argument("--repeats", type=int, default=3)
    run.add_argument("--allow-real", action="store_true")
    run.add_argument("--call-budget", type=int, default=0)
    run.add_argument("--max-retries", type=int, default=1)
    compare = sub.add_parser("compare")
    compare.add_argument("baseline")
    compare.add_argument("candidate")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            result = {"valid_cases": len(load_cases(Path(args.file)))}
        else:
            store = Store()
            if args.command == "init-db":
                store.init()
                result = {"schema": "ready"}
            elif args.command == "check":
                result = {"database_select_1": store.query("SELECT 1 AS value")[0]["value"]}
            elif args.command == "demo":
                result = demo(store)
            elif args.command == "quota":
                result = store.quota()
            elif args.command == "list":
                result = store.list_runs()
            elif args.command == "compare":
                result = compare_runs(store, args.baseline, args.candidate)
            elif args.command == "run":
                request = RunRequest(name=args.name, model=args.model, prompt=args.prompt, cases_file=args.cases,
                    case_ids=args.case_id, repeats=args.repeats, allow_real=args.allow_real,
                    call_budget=args.call_budget, max_retries=args.max_retries)
                run_id = prepare_run(store, request)
                print(f"Run ID: {run_id}")
                execute_run(store, run_id, args.stop_after)
                result = store.get_run(run_id)
            elif args.command == "resume":
                store.approve_resume(args.id, args.allow_real, args.call_budget)
                execute_run(store, args.id)
                result = store.get_run(args.id)
            elif args.command == "repeat":
                run_id = repeat_run(store, args.id, args.case_id, args.repeats, args.allow_real, args.call_budget)
                execute_run(store, run_id)
                result = store.get_run(run_id)
            elif args.command == "rescore":
                result = rescore_run(store, args.id)
            else:
                result = {**store.get_run(args.id), "results": store.items(args.id)}
                if args.command == "export":
                    folder = ROOT / "exports"
                    folder.mkdir(exist_ok=True)
                    path = folder / f"run-{result['id']}.json"
                    path.write_text(json.dumps(result, default=str, indent=2), encoding="utf-8")
                    result = {"export": str(path)}
        print(json.dumps(result, indent=2, default=str))
        return 0
    except Exception as error:
        print(f"Error: {safe_error(error)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

