"""Generate local database credentials, never an OpenRouter key."""
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main():
    path = ROOT / ".env"
    if path.exists():
        print("Existing .env preserved.")
        return
    password = secrets.token_hex(24)
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = text.replace("POSTGRES_PASSWORD=\n", f"POSTGRES_PASSWORD={password}\n")
    text = text.replace("DATABASE_URL=\n", f"DATABASE_URL=postgresql://truescore:{password}@127.0.0.1:5434/truescore\n")
    path.write_text(text, encoding="utf-8")
    print("Created ignored .env with generated local database credentials. No model key is needed.")


if __name__ == "__main__":
    main()

