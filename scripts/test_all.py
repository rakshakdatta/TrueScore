"""Create/reuse a separate test database; never delete or reset app data."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from harness.config import settings


def main():
    config = settings()
    info = conninfo_to_dict(config.database_url)
    db_name = info.get("dbname", "truescore")
    if db_name != "truescore":
        raise ValueError("Automatic test setup is restricted to the project's truescore database.")
    test_name = "truescore_test"
    with psycopg.connect(config.database_url, autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s",(test_name,)).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_name)))
    environment = {**os.environ, "TEST_DATABASE_URL": make_conninfo(config.database_url, dbname=test_name)}
    print("Running all tests against the separate truescore_test database. No real model calls.", flush=True)
    return subprocess.call([sys.executable,"-m","pytest","-q"],cwd=ROOT,env=environment)


if __name__ == "__main__":
    raise SystemExit(main())

