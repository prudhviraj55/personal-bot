import time

import pytest

from app import db, gmail_client, inbox, llm, router, triage
from app.gmail_client import GmailAuthError, Mail


def mail(i, subj="Hello", snip="s", sender="Ann <ann@x.com>", domain="x.com"):
    return Mail(i, "t", sender, domain, subj, 1700000000 + int(i[-1]), snip)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db.config, "DB_PATH", tmp_path / "t.db")
    mails = {f"m{i}": mail(f"m{i}") for i in range(1, 6)}
    fetched, classified = [], []
    monkeypatch.setattr(gmail_client, "service", lambda: object())
    monkeypatch.setattr(gmail_client, "list_unread_ids", lambda svc=None, **k: list(mails))
    monkeypatch.setattr(gmail_client, "get_mail", lambda svc, i: fetched.append(i) or mails[i])

    def fake_classify(m):
        classified.append(m.id)
        return triage.TriageResult(category="urgent" if m.id == "m1" else "noise", summary=f"sum {m.id}")
    monkeypatch.setattr(triage, "classify", fake_classify)
    return fetched, classified


def test_inbox_groups_and_hides_noise(env):
    out = inbox.run()
    assert "📬 Unread: 5" in out and "🔴 Urgent (1)" in out
    assert "⚪ Noise: 4" in out and "sum m2" not in out
    assert "sum m2" in inbox.run(show_all=True)


def test_second_run_uses_cache(env):
    fetched, classified = env
    inbox.run(); n = len(classified)
    inbox.run()
    assert len(classified) == n == 5 and len(fetched) == 5  # nothing refetched or reclassified


def test_budget_leaves_pending(env):
    out = inbox.run(budget_s=-1)
    assert "5 more still being processed" in out


def test_empty_inbox(env, monkeypatch):
    monkeypatch.setattr(gmail_client, "list_unread_ids", lambda svc=None, **k: [])
    assert "No unread" in inbox.run()


def test_linkedin_tag():
    rows = [dict(category="fyi", sender="LinkedIn <a@linkedin.com>", subject="Msg", summary="x",
                 received_ts=1, is_linkedin=1)]
    assert "🔗" in inbox.format_inbox(rows)


def test_router_commands():
    assert "Commands" in router.handle("help")
    assert "Commands" in router.handle("  HELP ")


def test_router_maps_errors(monkeypatch):
    def boom_auth(**k): raise GmailAuthError("Gmail access expired. Re-authorize.")
    monkeypatch.setattr(inbox, "run", boom_auth)
    assert "expired" in router.handle("inbox")

    def boom_llm(**k): raise llm.LLMUnavailable("down")
    monkeypatch.setattr(inbox, "run", boom_llm)
    assert "llama-server" in router.handle("inbox")

    def boom(**k): raise RuntimeError("secret detail")
    monkeypatch.setattr(inbox, "run", boom)
    out = router.handle("inbox")
    assert "secret detail" not in out and "went wrong" in out


def test_important_filters_to_urgent_and_needs_reply(env):
    out = inbox.run(only=inbox.IMPORTANT)
    assert "Important: 1 of 5" in out and "sum m1" in out and "sum m2" not in out
    assert "4 fyi/noise hidden" in out


def test_important_none(env, monkeypatch):
    monkeypatch.setattr(triage, "classify", lambda m: triage.TriageResult(category="noise", summary="n"))
    assert "Nothing urgent" in inbox.run(only=inbox.IMPORTANT)
