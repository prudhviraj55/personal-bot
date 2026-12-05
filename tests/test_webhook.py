import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app import config, db, main, whatsapp

SECRET, VERIFY, ME = "s3cret", "vtok", "15551234567"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WA_APP_SECRET", SECRET)
    monkeypatch.setattr(config, "WA_VERIFY_TOKEN", VERIFY)
    monkeypatch.setattr(config, "WA_ACCESS_TOKEN", "tok")
    monkeypatch.setattr(config, "WA_PHONE_NUMBER_ID", "123")
    monkeypatch.setattr(config, "WA_ALLOWED_NUMBER", ME)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    sent = []
    monkeypatch.setattr(whatsapp, "send_text", lambda to, text: sent.append((to, text)))
    with TestClient(main.app) as c:
        c.sent = sent
        yield c


def payload(msg_id="wamid.1", sender=ME, text="hi"):
    return json.dumps({"entry": [{"changes": [{"value": {"messages": [
        {"id": msg_id, "from": sender, "type": "text", "text": {"body": text}}]}}]}]}).encode()


def sign(raw, secret=SECRET):
    return "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


def post(c, raw, sig=None):
    return c.post("/webhook", content=raw, headers={"X-Hub-Signature-256": sig or sign(raw)})


def test_signature_valid_and_invalid():
    raw = b"{}"
    assert whatsapp.verify_signature(raw, sign(raw), SECRET)
    assert not whatsapp.verify_signature(raw, sign(raw, "other"), SECRET)
    assert not whatsapp.verify_signature(raw, None, SECRET)
    assert not whatsapp.verify_signature(raw, "sha256=", SECRET)
    assert not whatsapp.verify_signature(raw, sign(raw), "")  # no secret configured: fail closed


def test_challenge(client):
    ok = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": VERIFY,
                                        "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "x",
                                         "hub.challenge": "42"})
    assert bad.status_code == 403


def test_bad_signature_no_reply(client):
    r = post(client, payload(), sig="sha256=00")
    assert r.status_code == 403 and client.sent == []


def test_missing_signature_no_reply(client):
    assert client.post("/webhook", content=payload()).status_code == 403
    assert client.sent == []


def test_allowed_number_gets_reply(client):
    assert post(client, payload(text="help")).status_code == 200
    assert len(client.sent) == 1 and client.sent[0][0] == ME and "Commands" in client.sent[0][1]


def test_other_number_ignored_silently(client):
    r = post(client, payload(sender="19995550000"))
    assert r.status_code == 200 and client.sent == []


def test_dedupe(client):
    raw = payload(msg_id="wamid.dup")
    post(client, raw)
    post(client, raw)
    assert len(client.sent) == 1


def test_garbage_json_is_ok(client):
    raw = b"not json"
    assert post(client, raw).status_code == 200 and client.sent == []


def test_status_updates_ignored(client):
    raw = json.dumps({"entry": [{"changes": [{"value": {"statuses": [{"id": "x"}]}}]}]}).encode()
    assert post(client, raw).status_code == 200 and client.sent == []


def test_split_message():
    parts = whatsapp.split_message("word " * 3000, 4000)
    assert all(len(p) <= 4000 for p in parts) and len(parts) >= 4
    assert whatsapp.split_message("short") == ["short"]


def test_mark_seen(tmp_path):
    conn = db.connect(tmp_path / "d.db")
    assert db.mark_seen(conn, "a") and not db.mark_seen(conn, "a")


def test_startup_refuses_when_unconfigured(monkeypatch):
    monkeypatch.setattr(config, "WA_APP_SECRET", "")
    with pytest.raises(RuntimeError):
        with TestClient(main.app):
            pass
