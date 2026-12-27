import json

import httpx
import pytest
from pydantic import ValidationError

from harness.adapters import FakeAdapter, ModelError, OpenRouterAdapter
from harness.config import ROOT, safe_error
from harness.models import Case, RunRequest, load_cases, parse_cases
from harness.scorers import score_reply


def case(scorer="exact", expected="yes", **options):
    return Case(id="test", question="A synthetic question", expected=expected, scorer=scorer, **options)


@pytest.mark.parametrize("scorer,expected,reply,passed", [
    ("exact","yes"," YES ",True), ("exact","yes","yes!",False), ("exact","yes","",False),
    ("contains","water","Fresh WATER today",True), ("contains","water","dry",False),
    ("regex",r"\d{4}-\d{2}-\d{2}","2024-02-29",True), ("regex",r"\d+","42 cats",False),
    ("number","42","4.2e1",True), ("number","42","answer: 42",False),
    ("number","42","41 and 42",False), ("number","42","NaN",False),
    ("number","42","Infinity",False), ("number","42","",False),
])
def test_scores(scorer, expected, reply, passed):
    assert score_reply(case(scorer, expected), reply).passed is passed


def test_numeric_tolerance_and_case_sensitivity():
    assert score_reply(case("number","1.00",tolerance=.01), "1.01").passed
    assert not score_reply(case("number","1.00",tolerance=.01), "1.011").passed
    assert not score_reply(case("exact","BLUE",case_sensitive=True), "blue").passed


@pytest.mark.parametrize("change", [{"scorer":"made_up"},{"expected":"NaN","scorer":"number"},
    {"expected":"[","scorer":"regex"},{"expected":"(a+)+","scorer":"regex"}, {"surprise":True}])
def test_invalid_cases(change):
    with pytest.raises(ValueError):
        Case.model_validate({"id":"bad","question":"Q","expected":"A","scorer":"exact",**change})


def test_dataset_and_hashes():
    cases = load_cases(ROOT / "cases/cases.json")
    assert len(cases) == 20
    with pytest.raises(ValueError, match="Duplicate"):
        parse_cases([cases[0].model_dump(), cases[0].model_dump()])
    changed = cases[0].model_copy(update={"question":"Different question"})
    assert changed.fingerprint != cases[0].fingerprint


@pytest.mark.parametrize("model", ["paid/model", "openrouter/free", "provider/model:free?paid=true", "fake:v3"])
def test_only_explicit_free_models(model):
    with pytest.raises(ValidationError):
        RunRequest(model=model)


def test_fake_has_no_expected_answer_dependency():
    fake = FakeAdapter()
    assert fake.ask("[case:multiply]\n6 times 7?") == "42"
    assert fake.ask("[case:unknown]\nThe answer should be secret") == "No fixture reply for this case."
    assert fake.calls == 2


def test_openrouter_contract_with_mock_transport():
    saved, sent = [], []
    def respond(request):
        sent.append(json.loads(request.content))
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        return httpx.Response(200,json={"choices":[{"message":{"content":"42"}}],"usage":{"total_tokens":12}})
    adapter = OpenRouterAdapter("example/model:free","test-key",lambda:1,
        lambda *args,**kwargs:saved.append(kwargs),transport=httpx.MockTransport(respond))
    assert adapter.ask("6 times 7?") == "42"
    assert sent[0]["model"].endswith(":free")
    assert sent[0]["messages"][0]["role"] == "user"
    assert saved[-1]["reply"] == "42"


def test_429_retry_reserves_every_attempt(monkeypatch):
    monkeypatch.setattr("harness.adapters.time.sleep",lambda seconds:None)
    attempts, responses = [], iter([429,200])
    def respond(request):
        status = next(responses)
        return httpx.Response(status, json={"choices":[{"message":{"content":"yes"}}]},headers={"Retry-After":"0"})
    adapter = OpenRouterAdapter("example/model:free","test-key",lambda:attempts.append(1) or len(attempts),
        lambda *args,**kwargs:None,transport=httpx.MockTransport(respond))
    assert adapter.ask("Q") == "yes"
    assert len(attempts) == 2


def test_provider_error_body_never_logged():
    saved = []
    adapter = OpenRouterAdapter("example/model:free","never-print-this",lambda:1,
        lambda *args,**kwargs:saved.append(kwargs), max_retries=0,
        transport=httpx.MockTransport(lambda request:httpx.Response(401,json={"error":"never-print-this"})))
    with pytest.raises(ModelError,match="HTTP 401"):
        adapter.ask("Q")
    assert "never-print-this" not in str(saved)


def test_redaction(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY","example-private-value")
    assert "example-private-value" not in safe_error(ValueError("key: example-private-value"))

