from dataclasses import replace
import os
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from harness.adapters import FakeAdapter
from harness.api import create_app
from harness.compare import compare_runs
from harness.config import settings
from harness.db import BudgetExceeded, Store
from harness.models import Case, RunRequest
from harness.runner import execute_run, prepare_run, repeat_run, rescore_run

pytestmark = pytest.mark.integration


@pytest.fixture
def store():
    url = os.getenv("TEST_DATABASE_URL", "")
    from psycopg.conninfo import conninfo_to_dict
    if not url or not conninfo_to_dict(url).get("dbname", "").endswith("_test"):
        pytest.skip("Set TEST_DATABASE_URL to the dedicated _test database.")
    result = Store(replace(settings(), database_url=url, api_key="mock-key-only"))
    result.init()
    return result


def test_database_connects(store):
    assert store.query("SELECT 1 AS value")[0]["value"] == 1


def test_pause_resume_without_repeated_calls(store):
    fake = FakeAdapter()
    run = prepare_run(store, RunRequest(name="Pause test"))
    execute_run(store, run, stop_after=3, adapter=fake)
    assert store.get_run(run)["status"] == "paused"
    assert fake.calls == 3
    execute_run(store, run, adapter=fake)
    assert fake.calls == 20
    execute_run(store, run, adapter=fake)
    assert fake.calls == 20
    assert store.get_run(run)["processed"] == 20


def test_reply_recovered_after_crash_before_scoring(store):
    run = prepare_run(store, RunRequest(case_ids=["multiply"]))
    attempt = store.reserve(run,"multiply",1,"fake:v1")
    store.finish_attempt(attempt,reply="42")
    fake = FakeAdapter()
    execute_run(store,run,adapter=fake)
    assert fake.calls == 0
    assert store.get_run(run)["passed"] == 1


def test_ambiguous_request_not_silently_repeated(store):
    run = prepare_run(store, RunRequest(case_ids=["multiply"]))
    store.reserve(run,"multiply",1,"fake:v1")
    fake = FakeAdapter()
    execute_run(store,run,adapter=fake)
    assert fake.calls == 0
    assert store.items(run)[0]["error_kind"] == "interrupted"


def test_expected_fixture_comparison_and_repeat(store):
    a = prepare_run(store,RunRequest())
    b = prepare_run(store,RunRequest(model="fake:v2"))
    execute_run(store,a)
    execute_run(store,b)
    comparison = compare_runs(store,a,b)
    assert store.get_run(a)["passed"] == 17
    assert store.get_run(b)["passed"] == 17
    assert comparison["counts"] == {"still_passing":15,"still_failing":1,"regressed":2,"improved":2}
    repeated = repeat_run(store,b,["fraction"],repeats=3)
    execute_run(store,repeated)
    assert store.get_run(repeated)["total"] == 3
    before = store.items(a)
    revision = rescore_run(store,a)
    assert len(revision["scores"]) == 20
    assert store.items(a) == before


def test_changed_missing_and_error_are_not_regressions(store):
    first = Case(id="shared",question="Q",expected="A",scorer="exact")
    a = store.create_run(RunRequest(),[first],"P")
    b = store.create_run(RunRequest(),[first.model_copy(update={"expected":"B"}),
        first.model_copy(update={"id":"new"})],"P")
    execute_run(store,a)
    execute_run(store,b)
    assert compare_runs(store,a,b)["counts"] == {"missing_baseline":1,"case_changed":1}


def test_real_requires_consent_and_budget(store):
    with pytest.raises(ValueError,match="approval"):
        prepare_run(store,RunRequest(model="example/model:free"))
    run = prepare_run(store,RunRequest(model="example/model:free",case_ids=["multiply"],allow_real=True,call_budget=1,max_retries=0))
    store.reserve(run,"multiply",1,"example/model:free")
    with pytest.raises(BudgetExceeded,match="Approved"):
        store.reserve(run,"multiply",1,"example/model:free")


def test_api_and_origin_checks(store):
    with TestClient(create_app(store)) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/docs").status_code == 200
        assert client.post("/runs",json={},headers={"Origin":"https://unrelated.example"}).status_code == 403
        assert client.post("/runs",json={"model":"paid/model"}).status_code == 422
        response = client.post("/runs",json={"name":"API fake run","case_ids":["multiply"]})
        assert response.status_code == 202
        run_id = response.json()["id"]
        assert client.get(f"/runs/{run_id}").json()["passed"] == 1
        assert "OPENROUTER_API_KEY" not in client.get("/config").text
        assert client.get("/cases?file=../.env").status_code == 404


def test_run_lock_prevents_simultaneous_processing(store):
    run = prepare_run(store,RunRequest(case_ids=["multiply"]))
    with store.run_lock(run):
        with pytest.raises(ValueError,match="already"):
            execute_run(store,run)
    assert store.get_run(run)["processed"] == 0


def test_concurrent_quota_reservations_cannot_exceed_budget(store):
    from concurrent.futures import ThreadPoolExecutor
    used = store.quota()["used"]
    limited = Store(replace(store.config,daily_limit=used+1,min_interval=0))
    runs = [prepare_run(limited,RunRequest(model="example/model:free",case_ids=["multiply"],allow_real=True,
            call_budget=1,max_retries=0)) for _ in range(2)]
    def reserve(run):
        try:
            limited.reserve(run,"multiply",1,"example/model:free")
            return "reserved"
        except BudgetExceeded:
            return "blocked"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve,runs)) == ["blocked","reserved"]


def test_gemini_requires_free_project_confirmation(store):
    not_confirmed = Store(replace(store.config,gemini_key="mock-gemini-key",gemini_free_tier_confirmed=False))
    with pytest.raises(ValueError,match="Free Tier"):
        prepare_run(not_confirmed,RunRequest(model="gemini:gemini-3.8-flash",max_retries=0,case_ids=["multiply"],allow_real=True,call_budget=1))


def test_gemini_runner_with_mock_transport(store,monkeypatch):
    import httpx
    from harness.adapters import GeminiAdapter
    configured = Store(replace(store.config,gemini_key="mock-gemini-key",gemini_free_tier_confirmed=True,gemini_min_interval=0,min_interval=0))
    before = configured.quota("gemini")["used"]
    def make_adapter(*args):
        return GeminiAdapter(*args,transport=httpx.MockTransport(lambda request:httpx.Response(200,json={
            "candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"42"}]}}]})))
    monkeypatch.setattr("harness.runner.GeminiAdapter",make_adapter)
    run = prepare_run(configured,RunRequest(model="gemini:gemini-3.8-flash",max_retries=0,case_ids=["multiply"],allow_real=True,call_budget=1))
    execute_run(configured,run)
    assert configured.get_run(run)["passed"]==1
    assert configured.quota("gemini")["used"]==before+1
    execute_run(configured,run)
    assert configured.quota("gemini")["used"]==before+1
