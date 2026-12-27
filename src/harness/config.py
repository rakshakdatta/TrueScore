"""Load local settings without exposing credentials in logs or reprs."""
from dataclasses import dataclass, field
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_url: str = field(repr=False)
    api_key: str = field(default="", repr=False)
    daily_limit: int = 50
    min_interval: float = 3.1
    api_url: str = "http://127.0.0.1:8010"
    salespulse_path: str = ""
    salespulse_url: str = field(default="", repr=False)
    gemini_key: str = field(default="", repr=False)
    gemini_free_tier_confirmed: bool = False
    gemini_daily_limit: int = 20
    gemini_min_interval: float = 6.1


def settings() -> Settings:
    load_dotenv(ROOT / ".env", override=False)
    url = os.getenv("DATABASE_URL", "")
    if not url:
        raise ValueError("DATABASE_URL is missing. Run setup.ps1 first.")
    return Settings(
        database_url=url,
        api_key=os.getenv("OPENROUTER_API_KEY", ""),
        daily_limit=min(50, max(1, int(os.getenv("OPENROUTER_DAILY_LIMIT", "50")))),
        min_interval=max(3.1, float(os.getenv("OPENROUTER_MIN_INTERVAL", "3.1"))),
        api_url=os.getenv("API_URL", "http://127.0.0.1:8010"),
        salespulse_path=os.getenv("SALESPULSE_PATH", ""),
        salespulse_url=os.getenv("SALESPULSE_READONLY_URL", ""),
        gemini_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_free_tier_confirmed=os.getenv("GEMINI_FREE_TIER_CONFIRMED", "false").lower() == "true",
        gemini_daily_limit=min(20,max(1,int(os.getenv("GEMINI_DAILY_LIMIT", "20")))),
        gemini_min_interval=max(6.1,float(os.getenv("GEMINI_MIN_INTERVAL", "6.1"))),
    )


def safe_error(error: Exception) -> str:
    """Return a short diagnostic with locally configured secrets redacted."""
    import re
    text = str(error)
    for key in ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "DATABASE_URL", "SALESPULSE_READONLY_URL", "POSTGRES_PASSWORD"):
        secret = os.getenv(key, "")
        if secret:
            text = text.replace(secret, "[redacted]")
    text = re.sub(r"(?:postgres(?:ql)?://)[^\s'\"]+", "[database URL redacted]", text)
    text = re.sub(r"sk-or-[A-Za-z0-9_-]+", "[key redacted]", text)
    text = re.sub(r"AIza[A-Za-z0-9_-]+", "[key redacted]", text)
    return text[:600]

