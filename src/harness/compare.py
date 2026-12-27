"""Pair cases by ID, but compare only identical case snapshots."""
from collections import Counter, defaultdict

from harness.db import Store


def aggregate(items):
    groups = defaultdict(list)
    for item in items:
        groups[item["case_id"]].append(item)
    output = {}
    for case_id, rows in groups.items():
        valid = [row for row in rows if row["result_id"] is not None and row["error_kind"] is None]
        output[case_id] = {"case_hash": rows[0]["case_hash"], "question": rows[0]["content"]["question"],
            "expected": rows[0]["content"]["expected"], "trials": len(rows), "scored": len(valid),
            "pass_rate": sum(bool(row["passed"]) for row in valid)/len(valid) if valid else None,
            "errors": sum(row["error_kind"] is not None for row in rows),
            "missing": sum(row["result_id"] is None for row in rows), "replies": [row["raw_reply"] for row in rows]}
    return output


def compare_runs(store: Store, baseline_id, candidate_id):
    baseline, candidate = store.get_run(baseline_id), store.get_run(candidate_id)
    left, right = aggregate(store.items(baseline_id)), aggregate(store.items(candidate_id))
    rows = []
    for case_id in sorted(left.keys() | right.keys()):
        a, b = left.get(case_id), right.get(case_id)
        if a is None or b is None:
            label = "missing_baseline" if a is None else "missing_candidate"
        elif a["case_hash"] != b["case_hash"]:
            label = "case_changed"
        elif a["missing"] or b["missing"]:
            label = "pending"
        elif a["errors"] or b["errors"]:
            label = "error"
        elif a["pass_rate"] == b["pass_rate"]:
            label = "still_passing" if a["pass_rate"] == 1 else "still_failing" if a["pass_rate"] == 0 else "mixed"
        else:
            label = "improved" if b["pass_rate"] > a["pass_rate"] else "regressed"
        rows.append({"case_id": case_id, "label": label, "baseline": a, "candidate": b})
    return {"baseline_id": str(baseline_id), "candidate_id": str(candidate_id),
            "counts": dict(Counter(row["label"] for row in rows)), "cases": rows,
            "is_fake": baseline["model"].startswith("fake:") and candidate["model"].startswith("fake:"),
            "note": "Changes are observations, not significance claims. Repeat changed cases; a single flip may be randomness."}

