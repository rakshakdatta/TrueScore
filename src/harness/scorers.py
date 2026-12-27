"""Deterministic scoring. Wrong answers are different from scorer/API errors."""
from collections import Counter
from decimal import Decimal, InvalidOperation
import importlib.util
from pathlib import Path
import re

import psycopg

from harness.config import Settings, settings
from harness.models import Case, Score

SCORER_VERSION = "1.0.0"


def score_reply(case: Case, reply: str, config: Settings | None = None) -> Score:
    if not isinstance(reply, str) or not reply.strip():
        return Score(passed=False, value=0, reason="Empty reply.")
    actual, expected = reply.strip(), case.expected.strip()
    if case.scorer == "number":
        try:
            # Full-string conversion avoids accepting a correct number hidden among wrong ones.
            value = Decimal(actual)
            passed = value.is_finite() and abs(value-Decimal(expected)) <= Decimal(str(case.tolerance))
        except InvalidOperation:
            passed = False
        reason = f"Numeric comparison; absolute tolerance {case.tolerance}."
    elif case.scorer == "regex":
        passed = re.fullmatch(expected, actual[:20000], flags=0 if case.case_sensitive else re.IGNORECASE) is not None
        reason = "Full reply must match the expected regex."
    elif case.scorer == "sql_result":
        passed = sql_result(actual, expected, case.ordered, config or settings())
        reason = "Compared query result rows using the existing SalesPulse guard and read-only role."
    else:
        if not case.case_sensitive:
            actual, expected = actual.casefold(), expected.casefold()
        passed = actual == expected if case.scorer == "exact" else expected in actual
        reason = "Trimmed exact match." if case.scorer == "exact" else "Expected substring must be present."
    return Score(passed=bool(passed), value=1 if passed else 0, reason=reason)


def sql_result(actual: str, expected: str, ordered: bool, config: Settings) -> bool:
    if not config.salespulse_url or not config.salespulse_path:
        raise ValueError("SQL scorer needs SALESPULSE_READONLY_URL and SALESPULSE_PATH. It never uses the harness database.")
    # Reuse the existing SalesPulse environment instead of adding sqlglot to this project's stack.
    if importlib.util.find_spec("sqlglot") is None:
        import json
        import os
        import subprocess
        from harness.config import ROOT
        interpreter = Path(config.salespulse_path) / ".venv/Scripts/python.exe"
        if not interpreter.exists():
            interpreter = Path(config.salespulse_path) / ".venv/bin/python"
        if not interpreter.exists():
            raise ValueError("The existing SalesPulse virtual environment is required for its SQL guard.")
        environment = {key: value for key,value in os.environ.items() if key in ("SystemRoot","WINDIR","PATH","TEMP","TMP")}
        environment["SALESPULSE_READONLY_URL"] = config.salespulse_url
        environment["PYTHONPATH"] = str(Path(config.salespulse_path) / "src")
        result = subprocess.run([str(interpreter),str(ROOT / "scripts/salespulse_bridge.py")],
            input=json.dumps({"actual":actual,"expected":expected,"ordered":ordered}),text=True,
            capture_output=True,timeout=20,env=environment)
        if result.returncode:
            raise ValueError("SalesPulse rejected the SQL or its read-only connection failed. Check the existing guard and role configuration.")
        return bool(json.loads(result.stdout)["passed"])
    path = Path(config.salespulse_path) / "src/salespulse/sqlguard.py"
    spec = importlib.util.spec_from_file_location("truescore_salespulse_guard", path)
    if spec is None or spec.loader is None:
        raise ValueError("Existing SalesPulse SQL guard not found.")
    guard = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(guard)
    except ImportError as exc:
        raise ValueError("Run this optional scorer using the existing SalesPulse environment with its SQL guard dependencies.") from exc
    queries = [guard.check_sql(query) for query in (actual, expected)]
    with psycopg.connect(config.salespulse_url, connect_timeout=5) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        role = conn.execute("SELECT current_user,rolsuper,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=current_user").fetchone()
        if role != ("salespulse_readonly", False, False, False):
            raise ValueError("Only the existing salespulse_readonly role is permitted.")
        conn.execute("SET LOCAL statement_timeout = '5s'")
        conn.execute("SET LOCAL search_path = reporting")
        rows = []
        for query in queries:
            result = conn.execute(guard.with_row_limit(query, 201)).fetchall()
            if len(result) > 200:
                raise ValueError("SQL result exceeds the 200-row comparison limit; narrow the case.")
            rows.append([repr(tuple(row)) for row in result])
    return rows[0] == rows[1] if ordered else Counter(rows[0]) == Counter(rows[1])
