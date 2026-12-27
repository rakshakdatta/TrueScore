"""Verify and configure only the existing SalesPulse read-only connection."""
from dataclasses import replace
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "src"))
from harness.config import settings
from harness.scorers import sql_result


def main():
    config = settings()
    url = config.salespulse_url
    if not url:
        with (Path(config.salespulse_path) / ".env").open(encoding="utf-8") as source:
            for line in source:
                key,separator,value = line.partition("=")
                if separator and key.strip()=="READONLY_DATABASE_URL":
                    url = value.strip().strip("\"'")
                    break
    config = replace(config,salespulse_url=url)
    query = "SELECT count(*) FROM reporting.daily_sales"
    if not sql_result(query,query,False,config):
        raise ValueError("Equivalent read-only queries did not match.")
    try:
        sql_result("DELETE FROM reporting.daily_sales",query,False,config)
    except ValueError:
        pass
    else:
        raise ValueError("Write rejection failed.")
    path = ROOT / ".env"
    text = path.read_text(encoding="utf-8")
    if "SALESPULSE_READONLY_URL=\n" in text:
        path.write_text(text.replace("SALESPULSE_READONLY_URL=\n",f"SALESPULSE_READONLY_URL={url}\n"),encoding="utf-8")
    print("PASS: existing SalesPulse read-only queries matched; guard rejected a write before execution.")
    print("Read-only integration configured privately. Zero model calls. No credentials printed.")


if __name__=="__main__":
    try:
        main()
    except Exception:
        print("Integration not configured: check the existing SalesPulse environment and read-only connection.",file=sys.stderr)
        raise SystemExit(1)
