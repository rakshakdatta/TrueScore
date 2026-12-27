"""Validated public shapes and stable content hashes."""
import hashlib
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCORERS = ("exact", "contains", "regex", "number", "sql_result")
GEMINI_MODELS = ("gemini:gemini-3.8-flash", "gemini:gemini-3.5-flash-lite")


def content_hash(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$")
    question: str = Field(min_length=1, max_length=8000)
    expected: str = Field(min_length=1, max_length=8000)
    scorer: Literal["exact", "contains", "regex", "number", "sql_result"]
    tags: list[str] = Field(default_factory=list, max_length=12)
    case_sensitive: bool = False
    tolerance: float = Field(default=0, ge=0, le=1e9, allow_inf_nan=False)
    ordered: bool = False

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: list[str]) -> list[str]:
        if any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", tag) for tag in value):
            raise ValueError("Tags must be short letters, digits, underscores or hyphens.")
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def scorer_options(self):
        if self.scorer == "number":
            from decimal import Decimal, InvalidOperation
            try:
                if not Decimal(self.expected).is_finite():
                    raise ValueError("Numeric expected value must be finite.")
            except InvalidOperation as exc:
                raise ValueError("Numeric expected value must be a single number.") from exc
        if self.scorer == "regex":
            if len(self.expected) > 240 or re.search(r"\([^)]*[+*][^)]*\)[+*{]", self.expected):
                raise ValueError("Use a short regex without nested repetition.")
            try:
                re.compile(self.expected)
            except re.error as exc:
                raise ValueError(f"Invalid expected regex: {exc}") from exc
        return self

    @property
    def fingerprint(self) -> str:
        return content_hash(self.model_dump())


def parse_cases(value: object) -> list[Case]:
    if not isinstance(value, list) or not 1 <= len(value) <= 200:
        raise ValueError("A dataset must contain 1 to 200 case objects.")
    cases = [Case.model_validate(item) for item in value]
    seen: set[str] = set()
    for case in cases:
        if case.id in seen:
            raise ValueError(f"Duplicate case ID: {case.id}")
        seen.add(case.id)
    return cases


def load_cases(path: Path) -> list[Case]:
    if path.stat().st_size > 1_000_000:
        raise ValueError("Dataset must be smaller than 1 MB.")
    try:
        return parse_cases(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid dataset JSON on line {exc.lineno}: {exc.msg}") from exc


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(default="Evaluation", min_length=1, max_length=100)
    model: str = Field(default="fake:v1", max_length=160)
    prompt: str = Field(default="v1", pattern=r"^v[12]$")
    cases_file: str = Field(default="cases.json", pattern=r"^[a-zA-Z0-9_-]+\.json$")
    case_ids: list[str] = Field(default_factory=list, max_length=200)
    repeats: int = Field(default=1, ge=1, le=5)
    temperature: float = Field(default=0, ge=0, le=2, allow_inf_nan=False)
    max_tokens: int = Field(default=150, ge=1, le=2000)
    max_retries: int = Field(default=1, ge=0, le=2)
    allow_real: bool = False
    call_budget: int = Field(default=0, ge=0, le=50)

    @field_validator("model")
    @classmethod
    def free_models_only(cls, value: str) -> str:
        if value not in ("fake:v1", "fake:v2", *GEMINI_MODELS) and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.:-]+:free", value):
            raise ValueError("Choose a fake model, an explicit OpenRouter :free ID, or an allowlisted direct Gemini model.")
        return value

    @model_validator(mode="after")
    def gemini_single_attempt(self):
        if self.model.startswith("gemini:") and self.max_retries != 0:
            raise ValueError("Direct Gemini tests require max_retries=0; retries need a new approved run.")
        return self


class ResumeRequest(BaseModel):
    allow_real: bool = False
    call_budget: int = Field(default=0, ge=0, le=50)


class RepeatRequest(BaseModel):
    case_ids: list[str] = Field(min_length=1, max_length=200)
    repeats: int = Field(default=3, ge=2, le=5)
    allow_real: bool = False
    call_budget: int = Field(default=0, ge=0, le=50)


class Score(BaseModel):
    passed: bool
    value: float = Field(ge=0, le=1)
    reason: str

