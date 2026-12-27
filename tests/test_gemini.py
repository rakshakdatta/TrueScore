from dataclasses import replace
import json

import httpx
import pytest

from harness.adapters import GeminiAdapter, ModelError
from harness.config import Settings, safe_error
from harness.models import RunRequest


def adapter(handler,confirmed=True):
    saved,attempts = [],[]
    result = GeminiAdapter("gemini:gemini-3.8-flash","mock-google-key",
        lambda:attempts.append(1) or len(attempts),lambda *args,**kwargs:saved.append(kwargs),
        confirmed,transport=httpx.MockTransport(handler))
    return result,saved,attempts


def test_gemini_rest_contract_and_final_text_only():
    def respond(request):
        assert str(request.url)=="https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
        assert request.headers["x-goog-api-key"]=="mock-google-key"
        assert "key=" not in str(request.url)
        body = json.loads(request.content)
        assert body["contents"]==[{"role":"user","parts":[{"text":"Q"}]}]
        assert "tools" not in body
        assert "temperature" not in body["generationConfig"]
        return httpx.Response(200,json={"candidates":[{"finishReason":"STOP","content":{"parts":[
            {"text":"placeholder","thought":True},{"text":"53/756"}]}}],"usageMetadata":{"promptTokenCount":10,"candidatesTokenCount":3,"totalTokenCount":13}})
    model,saved,attempts = adapter(respond)
    assert model.ask("Q")=="53/756"
    assert saved[-1]["reply"]=="53/756"
    assert model.usage["total_tokens"]==13
    assert len(attempts)==1
    assert "mock-google-key" not in repr(model)


@pytest.mark.parametrize("status",[401,403,429,503])
def test_gemini_errors_do_not_retry_or_log_provider_body(status):
    model,saved,attempts = adapter(lambda request:httpx.Response(status,json={"error":{"message":"mock-google-key"}}))
    with pytest.raises(ModelError,match=f"HTTP {status}"):
        model.ask("Q")
    assert len(attempts)==1
    assert saved[-1]["status"]==status
    assert "mock-google-key" not in str(saved)


@pytest.mark.parametrize("payload",[{}, {"candidates":[]}, {"candidates":[{"finishReason":"MAX_TOKENS","content":{"parts":[{"text":"unfinished"}]}}]}])
def test_no_complete_reply_is_an_error(payload):
    model,saved,attempts = adapter(lambda request:httpx.Response(200,json=payload))
    with pytest.raises(ModelError):
        model.ask("Q")
    assert len(attempts)==1
    assert "reply" not in saved[-1]


def test_free_tier_confirmation_and_model_allowlist():
    with pytest.raises(ValueError,match="Free Tier"):
        adapter(lambda request:httpx.Response(200),confirmed=False)
    with pytest.raises(ValueError):
        RunRequest(model="gemini:gemini-4-carbon",max_retries=0)
    with pytest.raises(ValueError,match="max_retries"):
        RunRequest(model="gemini:gemini-3.8-flash")
    assert RunRequest(model="gemini:gemini-3.8-flash",max_retries=0).model.startswith("gemini:")


def test_google_key_redaction(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","example-google-secret")
    assert "example-google-secret" not in safe_error(ValueError("key=example-google-secret"))
    assert "example-google-secret" not in repr(Settings("private-db",gemini_key="example-google-secret"))
