"""Intent classification for free-form messages (JSON-schema constrained; no tool calling).
The model only picks a label + parameters. Code maps the label to a fixed handler, and the
only output channel is a text reply to the user."""
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app import llm

INTENTS = ["inbox", "important", "recent", "search", "summarize", "linkedin", "question", "chitchat", "unknown"]

SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "query": {"type": "string", "maxLength": 100},
        "count": {"type": "integer", "minimum": 0, "maximum": 20},
        "days": {"type": "integer", "minimum": 0, "maximum": 30},
    },
    "required": ["intent", "query", "count", "days"],
    "additionalProperties": False,
}

SYSTEM = """You route messages sent to a personal email assistant. Pick exactly one intent:
- inbox: wants the full list of unread / new mail.
- important: asks what is important, urgent, needs attention, or needs a reply (a filtered view).
- recent: wants to see the latest / last / most recent email(s). Put how many in count (1 if "last email").
- search: looking for specific mail by keyword, sender or topic. Put the keywords in query.
- summarize: wants a digest/summary of recent mail. Put how many in count if stated.
- linkedin: asks about LinkedIn messages or recruiter emails. Put the time window in days if stated.
- question: any other question about their email.
- chitchat: ONLY a greeting, goodbye or thanks.
- unknown: anything not about their email (stories, jokes, weather, general knowledge, coding...).
Use "" for query and 0 for count/days when not stated. Only classify; never answer."""


class Intent(BaseModel):
    intent: Literal["inbox", "important", "recent", "search", "summarize", "linkedin", "question", "chitchat", "unknown"]
    query: str = Field(default="", max_length=100)
    count: int = Field(default=0, ge=0, le=20)
    days: int = Field(default=0, ge=0, le=30)


def classify(text: str) -> Intent:
    raw = llm.chat_json(SYSTEM, text.strip()[:500], SCHEMA, name="intent", max_tokens=80)
    try:
        return Intent.model_validate(raw)
    except ValidationError:
        return Intent(intent="unknown")
