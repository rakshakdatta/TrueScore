"""Loopback-only FastAPI facade; backgrounds jobs stay resumable in PostgreSQL."""
from contextlib import asynccontextmanager
from uuid import UUID
from urllib.parse import urlparse

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from harness.config import ROOT, safe_error
from harness.db import Store
from harness.models import ResumeRequest, RepeatRequest, RunRequest, load_cases, parse_cases, GEMINI_MODELS
from pydantic import BaseModel, Field
import json


class DatasetUpload(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,60}\.json$")
    cases: list[dict] = Field(min_length=1, max_length=200)
from harness.runner import execute_run, prepare_run, repeat_run, rescore_run
from harness.compare import compare_runs


def create_app(store: Store | None = None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = store or Store()
        yield

    app = FastAPI(title="TrueScore", version="1.0.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
            parsed = urlparse(origin)
            if parsed.scheme != "http" or parsed.hostname not in ("localhost", "127.0.0.1") or parsed.port not in (8010, 8502):
                return JSONResponse({"detail": "Local origin required."}, status_code=403)
        return await call_next(request)

    @app.exception_handler(ValueError)
    async def bad_input(request, error):
        return JSONResponse({"detail": safe_error(error)}, status_code=400)

    @app.exception_handler(Exception)
    async def unavailable(request, error):
        return JSONResponse({"detail": "Local service unavailable. Check the database and project configuration."}, status_code=503)

    def db():
        return app.state.store

    def background_run(run_id):
        try:
            execute_run(db(), str(run_id))
        except Exception:
            pass  # The runner records a safe diagnostic on the run itself.

    @app.get("/health")
    def health():
        db().query("SELECT 1")
        return {"status": "ok", "mode": "local", "real_calls_enabled_by_default": False}

    @app.get("/config")
    def configuration():
        return {"has_openrouter_key": bool(db().config.api_key), "default_models": ["fake:v1", "fake:v2"],
                "has_gemini_key":bool(db().config.gemini_key),"gemini_free_tier_confirmed":db().config.gemini_free_tier_confirmed,
                "gemini_models":list(GEMINI_MODELS),"gemini_quota":db().quota("gemini"),
                "quota": db().quota(), "sql_scorer_configured": bool(db().config.salespulse_url)}

    @app.get("/datasets")
    def datasets():
        return [{"file": path.name, "count": len(load_cases(path))} for path in sorted((ROOT / "cases").glob("*.json"))]

    @app.post("/datasets", status_code=201)
    def add_dataset(request: DatasetUpload):
        checked = parse_cases(request.cases)
        path = ROOT / "cases" / request.name
        if path.exists():
            raise ValueError("That dataset already exists. Use a new name to preserve earlier evidence.")
        with path.open("x", encoding="utf-8") as handle:
            json.dump([case.model_dump() for case in checked], handle, indent=2)
        return {"file": request.name, "count": len(checked)}

    @app.get("/cases")
    def cases(file: str = "cases.json"):
        if file not in {p.name for p in (ROOT / "cases").glob("*.json")}:
            raise HTTPException(404, "Dataset not found.")
        return [case.model_dump() for case in load_cases(ROOT / "cases" / file)]

    @app.post("/runs", status_code=202)
    def start(request: RunRequest, tasks: BackgroundTasks):
        run_id = prepare_run(db(), request)
        tasks.add_task(background_run, run_id)
        return {"id": run_id, "status": "queued"}

    @app.get("/runs")
    def runs():
        return db().list_runs()

    @app.get("/runs/{run_id}")
    def run(run_id: UUID):
        return {**db().get_run(str(run_id)), "results": db().items(str(run_id))}

    @app.post("/runs/{run_id}/resume", status_code=202)
    def resume(run_id: UUID, request: ResumeRequest, tasks: BackgroundTasks):
        db().approve_resume(str(run_id), request.allow_real, request.call_budget)
        tasks.add_task(background_run, run_id)
        return {"id": str(run_id), "status": "queued"}

    @app.post("/runs/{run_id}/repeat", status_code=202)
    def repeat(run_id: UUID, request: RepeatRequest, tasks: BackgroundTasks):
        created = repeat_run(db(), str(run_id), request.case_ids, request.repeats, request.allow_real, request.call_budget)
        tasks.add_task(background_run, created)
        return {"id": created}

    @app.post("/runs/{run_id}/rescore")
    def rescore(run_id: UUID):
        return rescore_run(db(), str(run_id))

    @app.get("/compare")
    def compare(baseline: UUID, candidate: UUID):
        return compare_runs(db(), str(baseline), str(candidate))

    return app


app = create_app()
