"""Central configuration. Secrets come from environment / git-ignored .env only."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(name: str, default: str) -> Path:
    p = Path(os.environ.get(name, default)).expanduser()
    return p if p.is_absolute() else ROOT / p


# --- Google (read-only) ---
GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
GOOGLE_CREDENTIALS_FILE = _path("GOOGLE_CREDENTIALS_FILE", "credentials.json")
GOOGLE_TOKEN_FILE = _path("GOOGLE_TOKEN_FILE", "token.json")
GMAIL_QUERY = os.environ.get("GMAIL_QUERY", "is:unread in:inbox newer_than:7d")
GMAIL_MAX_MESSAGES = int(os.environ.get("GMAIL_MAX_MESSAGES", "25"))

# --- Local LLM (all inference stays on localhost) ---
LLAMA_URL = os.environ.get("LLAMA_URL", "http://localhost:8080")
LLM_TIMEOUT_S = float(os.environ.get("LLM_TIMEOUT_S", "60"))

# --- Storage ---
DB_PATH = _path("DB_PATH", "mail.db")

# --- WhatsApp Business Cloud API (Meta Graph) ---
GRAPH_API_VERSION = "v25.0"  # single place to bump; check developers.facebook.com/docs/graph-api/changelog
GRAPH_BASE = "https://graph.facebook.com"
WA_MAX_LEN = 4000  # WhatsApp text limit is 4096; keep headroom

WA_APP_SECRET = os.environ.get("WA_APP_SECRET", "")
WA_VERIFY_TOKEN = os.environ.get("WA_VERIFY_TOKEN", "")
WA_ACCESS_TOKEN = os.environ.get("WA_ACCESS_TOKEN", "")
WA_PHONE_NUMBER_ID = os.environ.get("WA_PHONE_NUMBER_ID", "")
WA_ALLOWED_NUMBER = "".join(c for c in os.environ.get("WA_ALLOWED_NUMBER", "") if c.isdigit())
WA_DRY_RUN = os.environ.get("WA_DRY_RUN", "") == "1"  # dev only: log instead of sending


def missing_wa_settings() -> list:
    """Names of required WhatsApp settings that are empty (values are never reported)."""
    req = {"WA_APP_SECRET": WA_APP_SECRET, "WA_VERIFY_TOKEN": WA_VERIFY_TOKEN,
           "WA_ACCESS_TOKEN": WA_ACCESS_TOKEN, "WA_PHONE_NUMBER_ID": WA_PHONE_NUMBER_ID,
           "WA_ALLOWED_NUMBER": WA_ALLOWED_NUMBER}
    return [k for k, v in req.items() if not v]
