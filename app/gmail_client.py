"""Read-only Gmail connector. Scope: gmail.readonly. Never sends/modifies/deletes."""
import base64
import os
import re
from dataclasses import dataclass
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import List

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from app import config


class GmailAuthError(Exception):
    """Credentials missing, expired or revoked. Message is safe to show the user."""


@dataclass
class Mail:
    id: str
    thread_id: str
    sender: str
    sender_domain: str
    subject: str
    received_ts: int
    snippet: str

    @property
    def is_linkedin(self) -> bool:
        d = self.sender_domain
        return d == "linkedin.com" or d.endswith(".linkedin.com")


def _write_private(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)


def _harden(path: Path) -> None:
    if path.exists() and (path.stat().st_mode & 0o077):
        os.chmod(path, 0o600)


def get_credentials(interactive: bool = False) -> Credentials:
    """Load/refresh the token. Only runs the browser flow when interactive=True."""
    _harden(config.GOOGLE_CREDENTIALS_FILE)
    _harden(config.GOOGLE_TOKEN_FILE)
    creds = None
    if config.GOOGLE_TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(
            str(config.GOOGLE_TOKEN_FILE), config.GMAIL_SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _write_private(config.GOOGLE_TOKEN_FILE, creds.to_json())
            return creds
        except RefreshError:
            if not interactive:
                raise GmailAuthError(
                    "Gmail access expired or was revoked. Re-authorize on your Mac: "
                    "`python -m app.cli auth` (Google 'Testing' apps expire tokens after 7 days).")
    if not interactive:
        raise GmailAuthError(
            "Gmail isn't authorized yet. Run `python -m app.cli auth` on your Mac.")
    if not config.GOOGLE_CREDENTIALS_FILE.exists():
        raise GmailAuthError(
            f"Missing {config.GOOGLE_CREDENTIALS_FILE.name}. Download the OAuth Desktop "
            "client JSON from Google Cloud Console (see README).")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(config.GOOGLE_CREDENTIALS_FILE), config.GMAIL_SCOPES)
    creds = flow.run_local_server(port=0)
    _write_private(config.GOOGLE_TOKEN_FILE, creds.to_json())
    return creds


def service():
    return build("gmail", "v1", credentials=get_credentials(), cache_discovery=False)


_service = service  # backwards-compatible alias


def _auth_guard(e: Exception):
    status = getattr(getattr(e, "resp", None), "status", None)
    if status in (401, 403):
        raise GmailAuthError("Gmail rejected the credentials. Run `python -m app.cli auth` on your Mac.")
    raise e


def _header(headers: list, name: str) -> str:
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def parse_message(msg: dict) -> Mail:
    headers = msg.get("payload", {}).get("headers", [])
    _, addr = parseaddr(_header(headers, "From"))
    try:
        ts = int(parsedate_to_datetime(_header(headers, "Date")).timestamp())
    except (TypeError, ValueError):
        ts = int(msg.get("internalDate", "0")) // 1000
    return Mail(
        id=msg["id"],
        thread_id=msg.get("threadId", ""),
        sender=_header(headers, "From"),
        sender_domain=addr.rsplit("@", 1)[-1].lower() if "@" in addr else "",
        subject=_header(headers, "Subject") or "(no subject)",
        received_ts=ts,
        snippet=msg.get("snippet", ""),
    )


def list_unread_ids(svc=None, limit: int = None, query: str = None) -> List[str]:
    """Ids only (cheap). Newest first."""
    from googleapiclient.errors import HttpError
    svc = svc or service()
    try:
        res = svc.users().messages().list(
            userId="me", q=query or config.GMAIL_QUERY,
            maxResults=limit or config.GMAIL_MAX_MESSAGES).execute()
    except HttpError as e:
        _auth_guard(e)
    return [m["id"] for m in res.get("messages", [])]


def get_mail(svc, msg_id: str) -> Mail:
    """Metadata + snippet only (no body)."""
    from googleapiclient.errors import HttpError
    try:
        msg = svc.users().messages().get(
            userId="me", id=msg_id, format="metadata",
            metadataHeaders=["From", "Subject", "Date"]).execute()
    except HttpError as e:
        _auth_guard(e)
    return parse_message(msg)


def fetch_unread(limit: int = None, query: str = None) -> List[Mail]:
    svc = service()
    return [get_mail(svc, i) for i in list_unread_ids(svc, limit, query)]


def _walk(part: dict):
    yield part
    for p in part.get("parts", []) or []:
        yield from _walk(p)


def fetch_body(msg_id: str, max_chars: int = 4000) -> str:
    """Full text body, only when explicitly asked. Never log the result."""
    msg = _service().users().messages().get(userId="me", id=msg_id, format="full").execute()
    for p in _walk(msg.get("payload", {})):
        if p.get("mimeType") == "text/plain" and p.get("body", {}).get("data"):
            raw = base64.urlsafe_b64decode(p["body"]["data"] + "==")
            return raw.decode("utf-8", "replace")[:max_chars]
    return re.sub(r"\s+", " ", msg.get("snippet", ""))
