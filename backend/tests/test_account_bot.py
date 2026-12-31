import sqlite3

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from test_accounts import signup, site  # noqa: F401
from test_content import server  # noqa: F401
from test_docs import as_user

from app import account_bot

URL = "/api/account/bot"


@pytest.fixture
def account(site, monkeypatch):  # noqa: F811
    client, app, settings, sent = site
    monkeypatch.setenv("COPYLEE_BOT_MASTER", Fernet.generate_key().decode())
    monkeypatch.delenv("COPYLEE_BOT_SITE_KEY", raising=False)
    assert client.get(URL).status_code == 401
    headers = signup(client, sent)
    return client, headers, app, sent, settings


def test_private_bot(account, monkeypatch):
    client, h, app, sent, settings = account
    profile = client.get(URL).json()
    assert profile["memory"] and not profile["hasKey"]
    secret = "sk-private-synthetic"
    assert client.put(URL, json=profile).status_code == 403
    data = {**profile, "name": "研究伙伴", "memories": ["引用用方括号", "私人事项"], "key": secret}
    r = client.put(URL, json=data, headers=h)
    assert r.status_code == 200 and secret not in r.text and r.json()["hasKey"]
    saved = r.json()
    assert client.get(URL).json() == saved and profile["bot"] == saved["bot"]
    assert client.put(URL, json=data, headers=h).status_code == 409
    with sqlite3.connect(settings.db_path) as db:
        sealed = db.execute("SELECT sealed FROM account_bot").fetchone()[0]
        assert secret.encode() not in sealed
    other, other_h = as_user(app, client, sent, "another@qq.com")
    assert other.get(URL).json()["bot"] != profile["bot"]
    assert other.put(URL, json=data, headers=other_h).status_code == 409
    messages = []

    def fake(p, m, k, msg):
        assert k == secret
        messages.extend(msg)
        return "已整理"

    monkeypatch.setattr(account_bot, "complete", fake)
    payload = dict(
        bot=saved["bot"], version=saved["version"], prompt="润色", excerpt="论文片段", memories=[0]
    )
    assert client.post(URL + "/ask", headers=h, json=payload).json()["answer"] == "已整理"
    assert "引用用方括号" in messages[0]["content"] and "私人事项" not in str(messages)
    saved = client.put(URL, headers=h, json={**saved, "memory": False}).json()
    messages.clear()
    assert (
        client.post(
            URL + "/ask", headers=h, json={**payload, "version": saved["version"]}
        ).status_code
        == 200
    )
    assert "引用用方括号" not in str(messages)
    assert not client.put(URL, headers=h, json={**saved, "deleteKey": True}).json()["hasKey"]


def test_site_limits(account, monkeypatch):
    client, h, *_ = account
    monkeypatch.setenv("COPYLEE_BOT_SITE_KEY", "private-site-key")
    monkeypatch.setenv("COPYLEE_BOT_DAILY", "1")
    monkeypatch.setenv("COPYLEE_BOT_MODEL", "test")
    profile = client.get(URL).json()
    assert "private-site-key" not in str(profile)
    payload = {"bot": profile["bot"], "version": profile["version"], "prompt": "test"}

    def fail(*args):
        raise HTTPException(502)

    monkeypatch.setattr(account_bot, "complete", fail)
    assert client.post(URL + "/ask", headers=h, json=payload).status_code == 502
    assert client.get(URL).json()["site"]["remaining"] == 1
    monkeypatch.setattr(account_bot, "complete", lambda *args: "OK")
    assert client.post(URL + "/ask", headers=h, json=payload).json()["remaining"] == 0
    assert client.post(URL + "/ask", headers=h, json=payload).status_code == 429
