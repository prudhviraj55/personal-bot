"""Client for the local llama-server. Localhost only; JSON-schema constrained output."""
import json
from urllib.parse import urlparse

import httpx

from app import config


class LLMUnavailable(Exception):
    """llama-server is down or returned garbage."""


def _assert_local(url: str) -> None:
    if urlparse(url).hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("LLAMA_URL must be localhost: email content must not leave this machine")


def chat_json(system: str, user: str, schema: dict, name: str = "out",
              max_tokens: int = 300) -> dict:
    _assert_local(config.LLAMA_URL)
    body = {
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": name, "strict": True, "schema": schema}},
    }
    try:
        r = httpx.post(f"{config.LLAMA_URL}/v1/chat/completions", json=body,
                       timeout=config.LLM_TIMEOUT_S)
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as e:
        raise LLMUnavailable(f"Local LLM unavailable ({type(e).__name__}). "
                             "Is llama-server running on :8080?") from e


def chat_text(system: str, user: str, max_tokens: int = 400, temperature: float = 0.2) -> str:
    _assert_local(config.LLAMA_URL)
    body = {"messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": temperature, "max_tokens": max_tokens}
    try:
        r = httpx.post(f"{config.LLAMA_URL}/v1/chat/completions", json=body,
                       timeout=config.LLM_TIMEOUT_S)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError) as e:
        raise LLMUnavailable(f"Local LLM unavailable ({type(e).__name__}).") from e
