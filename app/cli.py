"""Milestone 1 CLI:  python -m app.cli auth | triage"""
import sys
import time

from app import db, gmail_client, llm, triage

ORDER = {"urgent": 0, "needs_reply": 1, "fyi": 2, "noise": 3}
ICON = {"urgent": "🔴", "needs_reply": "🟡", "fyi": "🔵", "noise": "⚪"}


def render(rows: list) -> str:
    if not rows:
        return "No unread mail."
    rows = sorted(rows, key=lambda r: (ORDER[r["category"]], -(r["received_ts"] or 0)))
    out = []
    for r in rows:
        tag = " [LinkedIn]" if r["is_linkedin"] else ""
        out.append(f"{ICON[r['category']]} {r['category']:<11}{tag} {r['subject'][:70]}\n"
                   f"    {r['summary']}")
    return "\n".join(out)


def main(argv=None) -> int:
    cmd = (argv or sys.argv[1:] or ["triage"])[0]
    try:
        if cmd == "auth":
            gmail_client.get_credentials(interactive=True)
            print("Gmail authorized (read-only). Token saved with 0600 permissions.")
            return 0
        if cmd == "triage":
            t0 = time.time()
            mails = gmail_client.fetch_unread()
            conn = db.connect()
            rows = triage.triage_mails(conn, mails)
            print(render(rows))
            print(f"\n{len(rows)} messages in {time.time() - t0:.1f}s")
            return 0
        if cmd == "inbox":  # exactly what WhatsApp would send, without WhatsApp
            from app import router
            print(router.handle("inbox all" if "all" in (argv or sys.argv[1:]) else "inbox"))
            return 0
        print("usage: python -m app.cli [auth|triage|inbox [all]]")
        return 2
    except gmail_client.GmailAuthError as e:
        print(f"Gmail: {e}")
    except llm.LLMUnavailable as e:
        print(f"LLM: {e}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
