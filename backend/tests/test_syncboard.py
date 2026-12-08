import time

import pytest
from sqlmodel import Session, select
from test_content import ADMIN_EMAIL, ORIGIN, PASSWORD

from app.models import SyncboardLink, SyncboardToken, User

SECRET = "test-syncboard-client-secret-at-least-32-chars"
PRIVATE = {"X-Syncboard-Client-Secret": SECRET}


@pytest.fixture
def sb(server):
    client, app, settings = server
    settings.syncboard_client_secret = SECRET
    return client, app, settings


def login(client):
    result = client.post('/api/account/login', headers={"Origin": ORIGIN},
                         json={"email": ADMIN_EMAIL, "password": PASSWORD})
    assert result.status_code == 200
    return {"Origin": ORIGIN, "X-CSRF-Token": result.json()["csrf"]}


def start(client, name="我的电脑", platform="windows"):
    result = client.post('/api/syncboard/link/start', headers=PRIVATE,
                         json={"name": name, "platform": platform})
    assert result.status_code == 200, result.text
    return result.json()


def poll(client, device_code):
    return client.post('/api/syncboard/link/poll', headers=PRIVATE, json={"device_code": device_code})


def link_and_token(client, headers, **kw):
    link = start(client, **kw)
    assert client.post('/api/account/syncboard/link', headers=headers,
                       json={"code": link["user_code"], "approve": True}).status_code == 200
    result = poll(client, link["device_code"])
    assert result.status_code == 200, result.text
    return result.json()["token"]


def test_requires_client_secret(sb):
    client, _, settings = sb
    assert client.post('/api/syncboard/link/start', json={"name": "a", "platform": "windows"}).status_code == 401
    assert client.post('/api/syncboard/introspect', headers={"X-Syncboard-Client-Secret": "x" * 40},
                       json={"token": "t" * 40}).status_code == 401
    settings.syncboard_client_secret = ""
    assert client.post('/api/syncboard/link/start', headers=PRIVATE,
                       json={"name": "a", "platform": "windows"}).status_code == 503


def test_device_flow_issues_token_and_introspects(sb):
    client, _, _ = sb
    link = start(client)
    assert link["url"].endswith("/account?device=" + link["user_code"])
    assert poll(client, link["device_code"]).status_code == 202
    # The browser sees which app asks, before and after signing in.
    assert client.get('/api/account/syncboard/link', params={"code": link["user_code"]}).status_code == 401
    headers = login(client)
    info = client.get('/api/account/syncboard/link', params={"code": link["user_code"].lower().replace("-", "")})
    assert info.json()["name"] == "我的电脑"
    assert client.post('/api/account/syncboard/link', headers={"Origin": ORIGIN},
                       json={"code": link["user_code"], "approve": True}).status_code == 403
    assert client.post('/api/account/syncboard/link', headers=headers,
                       json={"code": link["user_code"], "approve": True}).status_code == 200
    result = poll(client, link["device_code"])
    assert result.status_code == 200
    token = result.json()["token"]
    # Single use.
    assert poll(client, link["device_code"]).status_code == 410
    me = client.post('/api/syncboard/introspect', headers=PRIVATE, json={"token": token})
    assert me.status_code == 200
    assert me.json()["user"]["id"] == "admin-user"
    assert me.json()["device"]["platform"] == "windows"
    devices = client.get('/api/account/syncboard/devices').json()["items"]
    assert [d["name"] for d in devices] == ["我的电脑"]
    assert client.post('/api/account/syncboard/devices/revoke', headers=headers,
                       json={"id": devices[0]["id"]}).status_code == 200
    assert client.post('/api/syncboard/introspect', headers=PRIVATE, json={"token": token}).status_code == 401


def test_denied_and_expired_links(sb):
    client, app, _ = sb
    headers = login(client)
    link = start(client, platform="android")
    assert client.post('/api/account/syncboard/link', headers=headers,
                       json={"code": link["user_code"], "approve": False}).status_code == 200
    assert poll(client, link["device_code"]).status_code == 403
    link = start(client)
    with Session(app.state.engine) as session:
        row = session.exec(select(SyncboardLink)).one()
        row.expires_at = time.time() - 1
        session.add(row)
        session.commit()
    assert poll(client, link["device_code"]).status_code == 410
    assert client.get('/api/account/syncboard/link', params={"code": link["user_code"]}).status_code == 404


def test_password_change_disable_and_revoke_end_tokens(sb):
    client, app, _ = sb
    headers = login(client)
    token = link_and_token(client, headers)
    assert client.post('/api/syncboard/revoke', headers=PRIVATE, json={"token": token}).status_code == 200
    assert client.post('/api/syncboard/introspect', headers=PRIVATE, json={"token": token}).status_code == 401

    token = link_and_token(client, headers)
    with Session(app.state.engine) as session:
        user = session.get(User, "admin-user")
        user.disabled = True
        session.add(user)
        session.commit()
    assert client.post('/api/syncboard/introspect', headers=PRIVATE, json={"token": token}).status_code == 401
    with Session(app.state.engine) as session:
        user = session.get(User, "admin-user")
        user.disabled = False
        session.add(user)
        session.commit()

    assert client.post('/api/syncboard/introspect', headers=PRIVATE, json={"token": token}).status_code == 200
    changed = client.post('/api/account/password', headers=headers,
                          json={"current": PASSWORD, "password": "another-password-123"})
    assert changed.status_code == 200, changed.text
    assert client.post('/api/syncboard/introspect', headers=PRIVATE, json={"token": token}).status_code == 401
    with Session(app.state.engine) as session:
        assert session.exec(select(SyncboardToken)).all() == []
