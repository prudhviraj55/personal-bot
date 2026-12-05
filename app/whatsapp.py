"""WhatsApp Business Cloud API (official Meta Graph API) helpers."""
import hashlib
import hmac
import logging
from typing import List, Optional, Tuple

import httpx

from app import config

log = logging.getLogger("bot.whatsapp")


class WhatsAppError(Exception):
    """Meta API call failed. Message is safe to log (never contains the token)."""


def verify_signature(raw_body: bytes, header: Optional[str], secret: Optional[str] = None) -> bool:
    """Check X-Hub-Signature-256 = 'sha256=' + HMAC-SHA256(app_secret, raw body). Fails closed."""
    secret = config.WA_APP_SECRET if secret is None else secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256="):])


def verify_challenge(mode: Optional[str], token: Optional[str]) -> bool:
    return (mode == "subscribe" and bool(config.WA_VERIFY_TOKEN) and bool(token)
            and hmac.compare_digest(token, config.WA_VERIFY_TOKEN))


def extract_text_messages(payload: dict) -> List[Tuple[str, str, str]]:
    """(message_id, sender_digits, text) for inbound text messages. Tolerates any shape."""
    out = []
    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                for m in (change.get("value") or {}).get("messages", []) or []:
                    if m.get("type") == "text" and m.get("id") and m.get("from"):
                        body = (m.get("text") or {}).get("body", "")
                        out.append((str(m["id"]), "".join(c for c in str(m["from"]) if c.isdigit()),
                                    str(body)))
    except (AttributeError, TypeError):
        return []
    return out


def is_allowed(sender_digits: str) -> bool:
    return bool(config.WA_ALLOWED_NUMBER) and hmac.compare_digest(
        sender_digits, config.WA_ALLOWED_NUMBER)


def split_message(text: str, limit: Optional[int] = None) -> List[str]:
    """Split on paragraph/line/space boundaries so each part fits WhatsApp's limit."""
    limit = limit or config.WA_MAX_LEN
    text = text.strip() or "(empty)"
    parts = []
    while len(text) > limit:
        cut = max(text.rfind("\n\n", 0, limit), text.rfind("\n", 0, limit), text.rfind(" ", 0, limit))
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    parts.append(text)
    return parts


def send_text(to_digits: str, text: str) -> None:
    """Send free-form text (only works inside the 24h customer-service window)."""
    url = f"{config.GRAPH_BASE}/{config.GRAPH_API_VERSION}/{config.WA_PHONE_NUMBER_ID}/messages"
    for part in split_message(text):
        if config.WA_DRY_RUN:
            log.info("DRY_RUN reply (%d chars)", len(part))
            continue
        try:
            r = httpx.post(url, timeout=15,
                           headers={"Authorization": f"Bearer {config.WA_ACCESS_TOKEN}"},
                           json={"messaging_product": "whatsapp", "to": to_digits,
                                 "type": "text", "text": {"body": part, "preview_url": False}})
        except httpx.HTTPError as e:
            raise WhatsAppError(f"network error sending reply: {type(e).__name__}") from e
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
            except ValueError:
                err = {}
            code = err.get("code")
            hint = " (24h window closed: message the bot first)" if code == 131047 else \
                   " (token invalid/expired)" if code == 190 else ""
            detail = (err.get("error_data") or {}).get("details") or err.get("message", "")
            raise WhatsAppError(f"Meta API {r.status_code} code={code} sub={err.get('error_subcode')}"
                                f"{hint} msg={str(detail)[:200]}")
