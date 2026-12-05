"""`inbox` command: unread Gmail, triaged locally, formatted for WhatsApp."""
import time
from email.utils import parseaddr
from typing import List, Tuple

from app import db, gmail_client, triage

BUDGET_S = 22  # stop classifying new mail after this; rest is reported as pending
ORDER = ["urgent", "needs_reply", "fyi", "noise"]
LABEL = {"urgent": "🔴 Urgent", "needs_reply": "🟡 Needs reply", "fyi": "🔵 FYI", "noise": "⚪ Noise"}


def collect(conn, budget_s: float = BUDGET_S) -> Tuple[List[dict], int]:
    """Cached rows are free. New mail is fetched+classified until the time budget runs out."""
    svc = gmail_client.service()
    ids = gmail_client.list_unread_ids(svc)
    deadline = time.monotonic() + budget_s
    rows, pending = [], 0
    for msg_id in ids:
        row = db.get_cached(conn, msg_id)
        if row is not None:
            rows.append(dict(row))
        elif time.monotonic() >= deadline:
            pending += 1
        else:
            rows.append(triage.triage_and_store(conn, gmail_client.get_mail(svc, msg_id)))
    return rows, pending


def _who(sender: str) -> str:
    name, addr = parseaddr(sender)
    return (name or addr or "unknown")[:30]


def format_rows(title: str, rows: List[dict]) -> str:
    """Flat list (used by search / linkedin)."""
    if not rows:
        return f"{title}: nothing found in your triaged mail."
    lines = [f"{title} ({len(rows)})"]
    for i, r in enumerate(rows, 1):
        tag = " 🔗" if r["is_linkedin"] else ""
        lines.append(f"{i}. {_who(r['sender'])}{tag} — {r['subject'][:60]} [{r['category']}]\n   {r['summary']}")
    return "\n".join(lines)


IMPORTANT = ("urgent", "needs_reply")


def format_inbox(rows: List[dict], pending: int = 0, show_all: bool = False, only=None) -> str:
    if not rows and not pending:
        return "📭 No unread mail in your inbox (last 7 days)."
    total = len(rows) + pending
    hidden = 0
    if only:
        hidden = len([r for r in rows if r["category"] not in only])
        rows = [r for r in rows if r["category"] in only]
        if not rows and not pending:
            return f"✅ Nothing urgent or needing a reply ({hidden} other unread). Send \"inbox\" to see them."
    rows = sorted(rows, key=lambda r: (ORDER.index(r["category"]), -(r["received_ts"] or 0)))
    lines = [f"📬 Important: {len(rows)} of {total} unread" if only else f"📬 Unread: {total}"]
    n = 0
    for cat in ORDER:
        group = [r for r in rows if r["category"] == cat]
        if not group:
            continue
        if cat == "noise" and not show_all:
            lines.append(f"\n{LABEL[cat]}: {len(group)} (send \"inbox all\" to list)")
            continue
        lines.append(f"\n{LABEL[cat]} ({len(group)})")
        for r in group:
            n += 1
            tag = " 🔗" if r["is_linkedin"] else ""
            lines.append(f"{n}. {_who(r['sender'])}{tag} — {r['subject'][:60]}\n   {r['summary']}")
    if only and hidden:
        lines.append(f"\n({hidden} fyi/noise hidden. Send \"inbox\" for everything.)")
    if pending:
        lines.append(f"\n⏳ {pending} more still being processed. Send \"inbox\" again in a minute.")
    return "\n".join(lines)


def run(show_all: bool = False, budget_s: float = BUDGET_S, only=None) -> str:
    conn = db.connect()
    try:
        rows, pending = collect(conn, budget_s)
    finally:
        conn.close()
    return format_inbox(rows, pending, show_all, only)
