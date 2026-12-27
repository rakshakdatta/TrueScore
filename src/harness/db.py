"""Small PostgreSQL repository. Each write commits before the next model call."""
from contextlib import contextmanager
import time
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from harness.config import ROOT, Settings, settings
from harness.models import Case, RunRequest, content_hash


class BudgetExceeded(RuntimeError):
    pass


class Store:
    def __init__(self, config: Settings | None = None):
        self.config = config or settings()

    def connect(self):
        return psycopg.connect(self.config.database_url, row_factory=dict_row, connect_timeout=5)

    def init(self):
        with self.connect() as conn:
            conn.execute((ROOT / "sql/schema.sql").read_text(encoding="utf-8"))

    def query(self, sql, args=()):
        with self.connect() as conn:
            return conn.execute(sql, args).fetchall()

    def execute(self, sql, args=()):
        with self.connect() as conn:
            conn.execute(sql, args)

    def create_run(self, request: RunRequest, cases: list[Case], prompt: str, parent=None):
        run_id = str(uuid4())
        real = not request.model.startswith("fake:")
        worst = len(cases) * request.repeats * (request.max_retries + 1)
        if real and (not request.allow_real or request.call_budget < worst):
            raise ValueError(f"Real run requires explicit approval for up to {worst} attempts, including retries.")
        gemini = request.model.startswith("gemini:")
        if gemini and (not self.config.gemini_key or not self.config.gemini_free_tier_confirmed):
            raise ValueError("Direct Gemini requires GEMINI_API_KEY and confirmation that its Google project is Free Tier with billing disabled.")
        if real and not gemini and not self.config.api_key:
            raise ValueError("No OpenRouter key configured. Use the fake model or set the key privately in .env.")
        with self.connect() as conn:
            conn.execute("""INSERT INTO runs(id,name,model,prompt_text,prompt_hash,dataset_hash,settings,parent_id,attempts_authorized)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (run_id, request.name, request.model, prompt, content_hash(prompt),
                 content_hash([c.model_dump() for c in cases]), Jsonb(request.model_dump(exclude={"allow_real", "call_budget"})),
                 parent, request.call_budget if real else 0))
            for position, case in enumerate(cases):
                conn.execute("INSERT INTO cases(hash,case_id,content) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                             (case.fingerprint, case.id, Jsonb(case.model_dump())))
                for trial in range(1, request.repeats + 1):
                    conn.execute("INSERT INTO run_cases(run_id,case_hash,case_id,trial,position) VALUES(%s,%s,%s,%s,%s)",
                                 (run_id, case.fingerprint, case.id, trial, position))
        return run_id

    def get_run(self, run_id):
        rows = self.query("""SELECT r.*, (SELECT count(*) FROM run_cases c WHERE c.run_id=r.id) AS total,
            (SELECT count(*) FROM results x WHERE x.run_id=r.id) AS processed,
            (SELECT count(*) FROM results x WHERE x.run_id=r.id AND x.passed) AS passed,
            (SELECT count(*) FROM results x WHERE x.run_id=r.id AND x.error_kind IS NOT NULL) AS errors,
            (SELECT avg(latency_ms) FROM results x WHERE x.run_id=r.id) AS latency_ms
            FROM runs r WHERE id=%s""", (run_id,))
        if not rows:
            raise ValueError("Run not found.")
        return rows[0]

    def list_runs(self, limit=100):
        ids = self.query("SELECT id FROM runs ORDER BY created_at DESC LIMIT %s", (limit,))
        return [self.get_run(row["id"]) for row in ids]

    def items(self, run_id):
        return self.query("""SELECT rc.case_id,rc.trial,rc.case_hash,c.content,x.id AS result_id,
            x.raw_reply,x.passed,x.score,x.reason,x.error,x.error_kind,x.latency_ms,x.usage
            FROM run_cases rc JOIN cases c ON c.hash=rc.case_hash
            LEFT JOIN results x ON x.run_id=rc.run_id AND x.case_id=rc.case_id AND x.trial=rc.trial
            WHERE rc.run_id=%s ORDER BY rc.position,rc.trial""", (run_id,))

    def set_status(self, run_id, status, error=None):
        self.execute("UPDATE runs SET status=%s,last_error=%s,finished_at=CASE WHEN %s='completed' THEN now() ELSE NULL END WHERE id=%s",
                     (status, error, status, run_id))

    @contextmanager
    def run_lock(self, run_id):
        with self.connect() as conn:
            locked = conn.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS locked", (str(run_id),)).fetchone()["locked"]
            if not locked:
                raise ValueError("This run is already being processed.")
            try:
                yield
            finally:
                conn.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (str(run_id),))

    def approve_resume(self, run_id, allow_real=False, call_budget=0):
        run = self.get_run(run_id)
        if not run["model"].startswith("fake:"):
            if not allow_real or not 1 <= call_budget <= 50:
                raise ValueError("Resuming real calls needs fresh approval and an explicit attempt budget.")
            self.execute("UPDATE runs SET attempts_authorized=attempts_authorized+%s WHERE id=%s", (call_budget, run_id))

    def reserve(self, run_id, case_id, trial, model):
        real = not model.startswith("fake:")
        with self.connect() as conn:
            # Shared across API, CLI, retries and processes, on the same database.
            conn.execute("SELECT pg_advisory_xact_lock(87239611)")
            if real:
                used = conn.execute("""SELECT count(*) AS n FROM call_attempts WHERE model NOT LIKE 'fake:%%'
                    AND (reserved_at AT TIME ZONE 'UTC')::date=(now() AT TIME ZONE 'UTC')::date""").fetchone()["n"]
                if used >= self.config.daily_limit:
                    raise BudgetExceeded("Local daily attempt budget reached. Wait for the next UTC day; no credits are needed.")
                if model.startswith("gemini:") and self.quota("gemini")["remaining"] < 1:
                    raise BudgetExceeded("Local Gemini daily safety cap reached. Provider limits may differ; wait rather than enable billing.")
                run = conn.execute("SELECT attempts_authorized FROM runs WHERE id=%s", (run_id,)).fetchone()
                run_used = conn.execute("SELECT count(*) AS n FROM call_attempts WHERE run_id=%s", (run_id,)).fetchone()["n"]
                if run_used >= run["attempts_authorized"]:
                    raise BudgetExceeded("Approved run attempt budget reached.")
                age = conn.execute("SELECT EXTRACT(EPOCH FROM (clock_timestamp()-max(reserved_at))) AS age FROM call_attempts WHERE model NOT LIKE 'fake:%%'").fetchone()["age"]
                if age is not None:
                    interval = max(self.config.min_interval,self.config.gemini_min_interval) if model.startswith("gemini:") else self.config.min_interval
                    time.sleep(max(0, interval - float(age)))
            return conn.execute("""INSERT INTO call_attempts(run_id,case_id,trial,model)
                VALUES(%s,%s,%s,%s) RETURNING id""", (run_id, case_id, trial, model)).fetchone()["id"]

    def finish_attempt(self, attempt_id, reply=None, usage=None, status=None, error=None):
        self.execute("""UPDATE call_attempts SET state=%s,raw_reply=%s,usage=%s,http_status=%s,error=%s,completed_at=now() WHERE id=%s""",
                     ("received" if reply is not None else "failed", reply, Jsonb(usage or {}), status, error, attempt_id))

    def last_attempt(self, run_id, case_id, trial):
        rows = self.query("SELECT * FROM call_attempts WHERE run_id=%s AND case_id=%s AND trial=%s ORDER BY id DESC LIMIT 1", (run_id, case_id, trial))
        return rows[0] if rows else None

    def save_result(self, run_id, item, reply=None, score=None, error=None, kind=None, latency=0, usage=None):
        self.execute("""INSERT INTO results(run_id,case_id,trial,raw_reply,passed,score,reason,error,error_kind,latency_ms,usage)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (run_id, item["case_id"], item["trial"], reply, score.passed if score else None,
             score.value if score else None, score.reason if score else None, error, kind, latency, Jsonb(usage or {})))

    def quota(self, provider=None):
        if provider == "gemini":
            used = self.query("""SELECT count(*) AS n FROM call_attempts WHERE model LIKE 'gemini:%%'
                AND (reserved_at AT TIME ZONE 'UTC')::date=(now() AT TIME ZONE 'UTC')::date""")[0]["n"]
            return {"used":used,"limit":self.config.gemini_daily_limit,"remaining":max(0,self.config.gemini_daily_limit-used),
                    "scope":"local Gemini safety cap in UTC, not Google's project quota; Google resets daily quota at midnight Pacific"}
        used = self.query("""SELECT count(*) AS n FROM call_attempts WHERE model NOT LIKE 'fake:%%'
            AND (reserved_at AT TIME ZONE 'UTC')::date=(now() AT TIME ZONE 'UTC')::date""")[0]["n"]
        return {"used": used, "limit": self.config.daily_limit, "remaining": max(0, self.config.daily_limit-used), "scope": "local database; other apps may use the same account quota"}

