"""Command router. Exact commands first (no LLM); anything else goes through intent classification.
Handlers are fixed code: the model picks a label, never an action. Output is text to the user only."""
import logging
import re

from app import db, gmail_client, inbox, intent, llm, qa

log = logging.getLogger("bot.router")

HELP = """🤖 Commands
inbox – triaged unread mail (inbox all: include noise)
important – only urgent / needs-reply mail
search <words> – find stored mail
summarize <n> – digest of your n most recent mails
help – this message

Or just ask: "any LinkedIn or recruiter emails this week?", "what needs a reply?" – or anything else, I can chat too.
(I answer from mail I've already triaged. Send inbox to refresh.)"""


def _search(query: str) -> str:
    conn = db.connect()
    try:
        return inbox.format_rows(f'🔎 "{query[:40]}"', db.search_rows(conn, query, limit=10))
    finally:
        conn.close()


def _recent(n: int) -> str:
    n = max(1, min(n, 10))
    conn = db.connect()
    try:
        rows = db.recent_rows(conn, n)
        if not rows:
            return "I haven't triaged any mail yet. Send \"inbox\" first."
        return inbox.format_rows(f"🕘 Latest {n}", rows) + qa.freshness(conn)
    finally:
        conn.close()


def _summarize(n: int) -> str:
    n = max(1, min(n, 20))
    conn = db.connect()
    try:
        rows = db.recent_rows(conn, n)
        if not rows:
            return "I haven't triaged any mail yet. Send \"inbox\" first."
        return f"📝 Last {len(rows)} emails\n{qa.digest(conn, rows)}"
    finally:
        conn.close()


def _linkedin(days: int) -> str:
    days = days or 7
    conn = db.connect()
    try:
        return inbox.format_rows(f"🔗 LinkedIn / recruiter, last {days}d", db.linkedin_rows(conn, days))
    finally:
        conn.close()


def _question(text: str) -> str:
    conn = db.connect()
    try:
        return qa.answer(conn, text)
    finally:
        conn.close()


GREETING_RE = re.compile(r"^\s*(hi|hello|hey|yo|thanks?|thank you|thx|good (morning|afternoon|evening)|bye|goodbye)\b[\s!.?]*$", re.I)


def _free_form(text: str) -> str:
    i = intent.classify(text)
    if i.intent == "chitchat" and not GREETING_RE.match(text):
        i = intent.Intent(intent="unknown")  # the 7B model over-uses chitchat; only real greetings count
    log.info("intent=%s", i.intent)
    if i.intent == "inbox":
        return inbox.run()
    if i.intent == "important":
        return inbox.run(only=inbox.IMPORTANT)
    if i.intent == "recent":
        return _recent(i.count or 1)
    if i.intent == "search":
        return _search(i.query or text)
    if i.intent == "summarize":
        return _summarize(i.count or 5)
    if i.intent == "linkedin":
        return _linkedin(i.days)
    if i.intent == "question":
        return _question(text)
    if i.intent == "chitchat":
        return "Hi! Ask me about your mail, or send \"help\" for commands."
    return qa.chat(text)  # anything that isn't about mail: plain conversation, no email data in the prompt


def handle(text: str) -> str:
    cmd, _, arg = text.strip().partition(" ")
    cmd, arg = cmd.lower(), arg.strip()
    try:
        if cmd == "help":
            return HELP
        if cmd == "inbox":
            return inbox.run(show_all=(arg.lower() == "all"))
        if cmd == "important":
            return inbox.run(only=inbox.IMPORTANT)
        if cmd == "search":
            return _search(arg) if arg else "Usage: search <words>"
        if cmd == "summarize":
            return _summarize(int(arg)) if arg.isdigit() else "Usage: summarize <n>  (e.g. summarize 5)"
        return _free_form(text)
    except gmail_client.GmailAuthError as e:
        return f"📭 {e}"
    except llm.LLMUnavailable:
        return "🤖 My local model isn't responding. Start llama-server on :8080, then try again."
    except Exception as e:  # never leak detail to the chat
        log.error("command failed: %s", type(e).__name__)
        return "⚠️ Something went wrong. Try again in a minute."
