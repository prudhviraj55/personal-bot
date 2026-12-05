"""SQLite cache of triage results, keyed by Gmail message id."""
import os
import sqlite3
import time
from pathlib import Path
from typing import Optional

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS triage (
    msg_id       TEXT PRIMARY KEY,
    thread_id    TEXT,
    sender       TEXT,
    subject      TEXT,
    received_ts  INTEGER,
    snippet      TEXT,
    category     TEXT NOT NULL,
    summary      TEXT NOT NULL,
    is_linkedin  INTEGER NOT NULL DEFAULT 0,
    processed_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_triage_received ON triage(received_ts DESC);
"""


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    path = Path(path or config.DB_PATH)
    new = not path.exists()
    if new:  # create with 0600 before sqlite touches it
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def get_cached(conn: sqlite3.Connection, msg_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM triage WHERE msg_id = ?", (msg_id,)).fetchone()


def save(conn: sqlite3.Connection, *, msg_id, thread_id, sender, subject,
         received_ts, snippet, category, summary, is_linkedin) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO triage (msg_id, thread_id, sender, subject, received_ts,"
        " snippet, category, summary, is_linkedin, processed_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (msg_id, thread_id, sender, subject, received_ts, snippet, category,
         summary, int(is_linkedin), int(time.time())),
    )
    conn.commit()


SEEN_SCHEMA = """
CREATE TABLE IF NOT EXISTS seen_messages (
    wa_id   TEXT PRIMARY KEY,
    seen_at INTEGER NOT NULL
);
"""


def mark_seen(conn: sqlite3.Connection, wa_id: str) -> bool:
    """Atomically record a WhatsApp message id. True if new, False if already seen."""
    conn.executescript(SEEN_SCHEMA)
    cur = conn.execute("INSERT OR IGNORE INTO seen_messages (wa_id, seen_at) VALUES (?, ?)",
                       (wa_id, int(time.time())))
    conn.commit()
    return cur.rowcount == 1


# ---- read queries over stored triage data (all parameterized) ----

def _esc(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


_FIELDS = ("subject", "sender", "snippet", "summary")


def _cutoff(days) -> int:
    return int(time.time() - days * 86400) if days else 0


def recent_rows(conn: sqlite3.Connection, n: int = 10, days=None) -> list:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM triage WHERE received_ts >= ? ORDER BY received_ts DESC LIMIT ?",
        (_cutoff(days), int(n)))]


def search_rows(conn: sqlite3.Connection, query: str, limit: int = 10, days=None) -> list:
    """Every term must appear (case-insensitive) in subject, sender, snippet or summary."""
    terms = [t for t in query.lower().split() if t][:6]
    if not terms:
        return []
    clauses, params = [], [_cutoff(days)]
    for t in terms:
        clauses.append("(" + " OR ".join(f"lower({f}) LIKE ? ESCAPE '\\'" for f in _FIELDS) + ")")
        params += [f"%{_esc(t)}%"] * len(_FIELDS)
    params.append(int(limit))
    sql = ("SELECT * FROM triage WHERE received_ts >= ? AND " + " AND ".join(clauses)
           + " ORDER BY received_ts DESC LIMIT ?")
    return [dict(r) for r in conn.execute(sql, params)]


RECRUITER_WORDS = ("recruiter", "recruiting", "hiring", "opportunity", "job opening", "open position")


def linkedin_rows(conn: sqlite3.Connection, days: int = 7, limit: int = 15) -> list:
    """LinkedIn notification mail (sender domain) plus recruiter-style mail from anywhere."""
    like = " OR ".join(f"lower({f}) LIKE ?" for f in ("subject", "snippet", "summary")
                       for _ in RECRUITER_WORDS)
    params = [_cutoff(days)]
    params += [f"%{w}%" for _ in ("subject", "snippet", "summary") for w in RECRUITER_WORDS]
    params.append(int(limit))
    return [dict(r) for r in conn.execute(
        f"SELECT * FROM triage WHERE received_ts >= ? AND (is_linkedin = 1 OR {like})"
        " ORDER BY received_ts DESC LIMIT ?", params)]


def stats(conn: sqlite3.Connection) -> dict:
    r = conn.execute("SELECT COUNT(*) n, MAX(processed_at) last FROM triage").fetchone()
    return {"count": r["n"], "last_processed": r["last"]}
