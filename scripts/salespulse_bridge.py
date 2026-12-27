"""Run only in the existing SalesPulse environment. Credentials never go on argv."""
from collections import Counter
import json
import os
import sys

import psycopg
from salespulse.sqlguard import check_sql, with_row_limit


def main():
    value = json.load(sys.stdin)
    queries = [check_sql(value[key]) for key in ("actual","expected")]
    with psycopg.connect(os.environ["SALESPULSE_READONLY_URL"],connect_timeout=5) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        role = conn.execute("SELECT current_user,rolsuper,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=current_user").fetchone()
        if role != ("salespulse_readonly",False,False,False):
            raise ValueError("Read-only role required.")
        conn.execute("SET LOCAL statement_timeout='5s'")
        conn.execute("SET LOCAL search_path=reporting")
        results = []
        for query in queries:
            rows = conn.execute(with_row_limit(query,201)).fetchall()
            if len(rows)>200:
                raise ValueError("Too many rows.")
            results.append([repr(tuple(row)) for row in rows])
    passed = results[0]==results[1] if value.get("ordered") else Counter(results[0])==Counter(results[1])
    print(json.dumps({"passed":passed}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("SQL rejected or read-only database unavailable.",file=sys.stderr)
        raise SystemExit(1)
