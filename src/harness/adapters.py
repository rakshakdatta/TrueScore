"""The same ask(prompt) interface for deterministic fixtures and free models."""
from dataclasses import dataclass, field
import time
from typing import Callable, Protocol

import httpx


class Adapter(Protocol):
    usage: dict
    def ask(self, prompt: str) -> str: ...


class ModelError(RuntimeError):
    pass


# Deliberately authored fixture replies, independent of expected answers.
FIXTURES = {
    "capital-india": "New Delhi", "multiply": "42", "prime": "29",
    "fraction": "0.75", "rounding": "3.14", "discount": "80",
    "mean": "20", "unit": "1000", "sequence": "32",
    "sort": "apple, banana, cherry", "json": '{"status":"ok"}',
    "email": "test@example.com", "date": "2024-02-29", "weekday": "Thursday",
    "translation": "bonjour", "summary": "Plants use sunlight to convert carbon dioxide and water into sugars.",
    "sql": "SELECT COUNT(*) FROM orders;", "negation": "no",
    "reasoning": "Alice", "format": "BLUE",
}


@dataclass
class FakeAdapter:
    profile: str = "fake:v1"
    calls: int = 0
    usage: dict = field(default_factory=dict)

    def ask(self, prompt: str) -> str:
        self.calls += 1
        marker = prompt.rsplit("[case:", 1)[-1].split("]", 1)[0]
        answer = FIXTURES.get(marker, "No fixture reply for this case.")
        # Fixed changes create inspectable regressions, never model-quality claims.
        variant = self.profile == "fake:v2" or "PROMPT_VERSION:2" in prompt
        overrides = ({"fraction": "0.74", "translation": "hola", "format": "blue", "sql": "SELECT count(*) FROM orders;"}
                     if variant else {"format": "Blue!", "sql": "There are many SQL options.", "reasoning": "Bob"})
        return overrides.get(marker, answer)


@dataclass
class OpenRouterAdapter:
    model: str
    api_key: str = field(repr=False)
    reserve: Callable[[], int] = field(repr=False)
    persist: Callable = field(repr=False)
    temperature: float = 0
    max_tokens: int = 150
    max_retries: int = 1
    transport: httpx.BaseTransport | None = field(default=None, repr=False)
    usage: dict = field(default_factory=dict)

    def __post_init__(self):
        from harness.models import RunRequest
        RunRequest(model=self.model)
        if not self.model.endswith(":free") or not self.api_key:
            raise ValueError("An explicit :free model and a privately configured key are required.")

    def ask(self, prompt: str) -> str:
        for retry in range(self.max_retries + 1):
            attempt = self.reserve()
            try:
                with httpx.Client(timeout=httpx.Timeout(45, connect=10), transport=self.transport, follow_redirects=False) as client:
                    response = client.post("https://openrouter.ai/api/v1/chat/completions",
                        headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                        json={"model": self.model, "messages": [{"role": "user", "content": prompt}],
                              "temperature": self.temperature, "max_tokens": self.max_tokens, "stream": False})
                if response.status_code != 200:
                    # Do not persist provider bodies: they can echo request credentials.
                    error = f"OpenRouter HTTP {response.status_code}."
                    self.persist(attempt, status=response.status_code, error=error)
                    if response.status_code == 429 and retry < self.max_retries:
                        try:
                            delay = float(response.headers.get("Retry-After", "3.1"))
                        except ValueError:
                            delay = 3.1
                        if delay > 60:
                            raise ModelError("Rate limit requires a longer wait. Resume later.")
                        time.sleep(max(3.1, delay) * (retry+1))
                        continue
                    raise ModelError(error)
                payload = response.json()
                choices = payload.get("choices", [])
                if payload.get("error") or not choices:
                    raise ModelError("OpenRouter returned no completion choices.")
                reply = choices[0].get("message", {}).get("content")
                if not isinstance(reply, str):
                    raise ModelError("OpenRouter returned no text content.")
                self.usage = {key: value for key, value in payload.get("usage", {}).items()
                              if key in ("prompt_tokens", "completion_tokens", "total_tokens") and isinstance(value, int)}
                self.persist(attempt, reply=reply, usage=self.usage, status=200)
                return reply
            except httpx.HTTPError:
                self.persist(attempt, error="Network or timeout error; no automatic retry because delivery may be ambiguous.")
                raise ModelError("Network or timeout error.") from None
            except (ValueError, KeyError, IndexError, TypeError):
                self.persist(attempt, error="Malformed OpenRouter response.")
                raise ModelError("Malformed OpenRouter response.") from None
            except ModelError as error:
                self.persist(attempt, error=str(error))
                raise
        raise ModelError("Retry limit reached.")


def fake_ask(prompt: str) -> str:
    return FakeAdapter().ask(prompt)


@dataclass
class GeminiAdapter:
    """Direct Google REST API; one attempt, no tools, no provider fallback."""
    model: str
    api_key: str = field(repr=False)
    reserve: Callable[[],int] = field(repr=False)
    persist: Callable = field(repr=False)
    free_tier_confirmed: bool = False
    temperature: float = 0
    max_tokens: int = 150
    transport: httpx.BaseTransport | None = field(default=None,repr=False)
    usage: dict = field(default_factory=dict)

    def __post_init__(self):
        from harness.models import GEMINI_MODELS
        if self.model not in GEMINI_MODELS or not self.api_key or not self.free_tier_confirmed:
            raise ValueError("Use an allowlisted Gemini model with a key from a confirmed Free Tier project with billing disabled.")

    def ask(self,prompt: str) -> str:
        attempt = self.reserve()
        model_id = self.model.removeprefix("gemini:")
        generation = {"maxOutputTokens":self.max_tokens,"candidateCount":1}
        if model_id == "gemini-3.5-flash-lite":
            generation["temperature"] = self.temperature
        try:
            with httpx.Client(timeout=httpx.Timeout(45,connect=10),transport=self.transport,follow_redirects=False) as client:
                response = client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent",
                    headers={"x-goog-api-key":self.api_key,"Content-Type":"application/json"},
                    json={"contents":[{"role":"user","parts":[{"text":prompt}]}],
                          "generationConfig":generation})
        except httpx.HTTPError:
            self.persist(attempt,error="Gemini network or timeout error. No automatic retry.")
            raise ModelError("Gemini network or timeout error. No automatic retry.") from None
        if response.status_code != 200:
            message = f"Gemini HTTP {response.status_code}. No automatic retry."
            self.persist(attempt,status=response.status_code,error=message)
            raise ModelError(message)
        try:
            payload = response.json()
            candidate = payload["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise ValueError("No complete response.")
            parts = candidate["content"]["parts"]
            reply = "".join(part["text"] for part in parts
                            if isinstance(part,dict) and isinstance(part.get("text"),str) and not part.get("thought",False))
            if not reply.strip():
                raise ValueError("No final text.")
            metadata = payload.get("usageMetadata",{})
            self.usage = {name:metadata[field] for name,field in (
                ("prompt_tokens","promptTokenCount"),("completion_tokens","candidatesTokenCount"),("total_tokens","totalTokenCount"))
                if isinstance(metadata.get(field),int)}
        except (ValueError,KeyError,IndexError,TypeError,AttributeError):
            self.persist(attempt,status=200,error="Gemini returned no complete final text. Check safety or output-token limits; no retry was made.")
            raise ModelError("Gemini returned no complete final text.") from None
        self.persist(attempt,reply=reply,usage=self.usage,status=200)
        return reply

