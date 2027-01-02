from sqlmodel import Session
from test_content import ADMIN_EMAIL, ORIGIN, PASSWORD, create_post
from test_security import account_login

from app.auth import COOKIE, revoke_admin


def test_dashboard_preferences(server):
    client, app, _ = server
    url = "/api/account/dashboard"
    assert client.patch(url, json={}).status_code == 401
    headers = account_login(client)
    assert client.get("/api/account/me").json()["dashboard"] == {}
    assert client.patch(url, json={"enabled": False}).status_code == 403
    assert client.patch(url, headers=headers, json={"enabled": False}).status_code == 200
    assert client.patch(url, headers=headers, json={"stars": ["doc:abc"]}).json() == {
        "enabled": False, "stars": ["doc:abc"]}
    assert client.patch(url, headers=headers, json={"admin": True}).status_code == 422
    with Session(app.state.engine) as session:
        revoke_admin(session, ADMIN_EMAIL)
    assert client.patch(url, headers=headers, json={"tools": []}).status_code == 403
    assert client.get("/api/account/browsers").status_code == 403


def test_browser_requires_site_session_and_limits_admin_scope(server):
    client, _, _ = server
    headers = account_login(client)
    data = {"email": ADMIN_EMAIL, "password": PASSWORD}
    login = client.post("/api/auth/login?trust=1", headers=headers, json=data)
    assert login.status_code == 200
    assert "copylee_content_device" in login.cookies
    devices = client.get("/api/account/browsers").json()
    assert devices[0]["current"] and "secret" not in devices[0]
    client.cookies.delete(COOKIE)
    limited = client.get("/api/auth/me").json()
    assert limited["limited"]
    assert client.get("/api/admin/accounts").status_code == 401
    assert "redirect" in client.get("/api/permissions/access").json()
    assert client.get("/api/admin/inbox").status_code == 200
    assert client.post("/api/admin/posts", headers=headers, json={}).status_code == 403
    create_post(client, {"Origin": ORIGIN, "X-CSRF-Token": limited["csrf"]})
    assert client.delete("/api/account/browsers/all", headers=headers).status_code == 200
    client.cookies.update(login.cookies)
    assert client.get("/api/admin/inbox").status_code == 401
    assert not client.get("/api/account/browsers").json()


def test_trusted_browser_logout(server):
    client, _, _ = server
    headers = account_login(client)
    login = client.post("/api/auth/login?trust=1", headers=headers,
                        json={"email": ADMIN_EMAIL, "password": PASSWORD})
    client.cookies.delete(COOKIE)
    assert client.post("/api/account/logout", headers=headers).status_code == 200
    client.cookies.update(login.cookies)
    assert client.get("/api/auth/me").status_code == 401
