import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import HTTPException
from sqlmodel import Session, select
from test_content import ADMIN_EMAIL, PASSWORD

from app import zhihu_oauth
from app.models import Content, User, ZhihuIdentity

SECRET = "test-parallax-client-secret-at-least-32-chars"
PRIVATE = {"X-Parallax-Client-Secret": SECRET}
VERIFIER = "parallax-verifier-" + "b" * 40
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
STATE = "parallax-state-at-least-20-characters"


@pytest.fixture
def px(server, monkeypatch):
    client, app, settings = server
    settings.parallax_url = "https://parallax.copylee.test"
    settings.parallax_client_secret = SECRET
    settings.zhihu_app_id = "1408"
    settings.zhihu_app_key = "test-key"
    with Session(app.state.engine) as session:
        row = session.get(Content, "accounts")
        row.value = {**row.value, "registrationOpen": True}
        session.add(row)
        session.commit()
    who = {"id": "969570047710216200", "name": "知乎答主", "avatar": "https://picx.zhimg.com/a.jpg"}
    calls = []

    def fetch(settings, code):
        calls.append(code)
        if who.get("fail"):
            raise HTTPException(502, "暂时无法完成知乎验证，请重新登录")
        return {k: v for k, v in who.items() if k != "fail"}

    monkeypatch.setattr(zhihu_oauth, "fetch_identity", fetch)
    return client, app, settings, who, calls


def follow(client, response):
    assert response.status_code == 302, response.text
    return urlsplit(response.headers["location"])


def zhihu_login(client, code="zhihu-grant"):
    """走完 Parallax → 知乎 → 主站回调 → 签发授权码，返回跳回 Parallax 的查询参数。"""
    r = client.get("/api/parallax/authorize", params={"state": STATE, "code_challenge": CHALLENGE,
                                                      "provider": "zhihu"}, follow_redirects=False)
    start = follow(client, r)
    assert start.path == "/api/account/zhihu/start"
    zhihu = follow(client, client.get(start.path + "?" + start.query, follow_redirects=False))
    assert zhihu.netloc == "openapi.zhihu.com"
    q = parse_qs(zhihu.query)
    assert q["app_id"] == ["1408"] and q["redirect_uri"][0].endswith("/api/account/zhihu/callback")
    back = follow(client, client.get("/api/account/zhihu/callback", params={"authorization_code": code},
                                     follow_redirects=False))
    assert back.path == "/api/parallax/authorize"
    final = follow(client, client.get(back.path + "?" + back.query, follow_redirects=False))
    assert final.netloc == "parallax.copylee.test" and final.path == "/auth/callback"
    return parse_qs(final.query)


def test_zhihu_login_creates_account_and_exchanges_once(px):
    client, app, _, _, calls = px
    q = zhihu_login(client)
    assert q["state"] == [STATE] and calls == ["zhihu-grant"]
    r = client.post("/api/parallax/exchange", headers=PRIVATE, json={"code": q["code"][0], "verifier": VERIFIER})
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    assert user["name"] == "知乎答主" and user["zhihu"] is True and user["avatar"].startswith("https://picx")
    # 授权码只能用一次
    again = client.post("/api/parallax/exchange", headers=PRIVATE, json={"code": q["code"][0], "verifier": VERIFIER})
    assert again.status_code == 400
    with Session(app.state.engine) as session:
        binding = session.get(ZhihuIdentity, "969570047710216200")
        assert binding.user_id == user["id"]
        assert session.get(User, user["id"]).email.endswith("@" + zhihu_oauth.EMAIL_DOMAIN)

    # 再次知乎登录沿用同一个账户
    client.cookies.clear()
    q = zhihu_login(client, "second")
    r = client.post("/api/parallax/exchange", headers=PRIVATE, json={"code": q["code"][0], "verifier": VERIFIER})
    assert r.json()["user"]["id"] == user["id"]
    with Session(app.state.engine) as session:
        assert len(session.exec(select(ZhihuIdentity)).all()) == 1


def test_exchange_needs_secret_and_verifier(px):
    client = px[0]
    q = zhihu_login(client)
    assert client.post("/api/parallax/exchange", json={"code": q["code"][0], "verifier": VERIFIER}).status_code == 401
    bad = client.post("/api/parallax/exchange", headers=PRIVATE, json={"code": q["code"][0], "verifier": "x" * 43})
    assert bad.status_code == 400


def test_callback_without_browser_cookie_is_refused(px):
    client, _, _, _, calls = px
    r = client.get("/api/account/zhihu/callback", params={"authorization_code": "forged"}, follow_redirects=False)
    assert r.status_code == 400 and "重新" in r.text and calls == []


def test_zhihu_failure_returns_to_parallax(px):
    client, _, _, who, _ = px
    who["fail"] = True
    r = client.get("/api/parallax/authorize", params={"state": STATE, "code_challenge": CHALLENGE,
                                                      "provider": "zhihu"}, follow_redirects=False)
    start = follow(client, r)
    follow(client, client.get(start.path + "?" + start.query, follow_redirects=False))
    back = follow(client, client.get("/api/account/zhihu/callback", params={"authorization_code": "x"},
                                     follow_redirects=False))
    q = parse_qs(back.query)
    assert back.netloc == "parallax.copylee.test" and q["error"] == ["zhihu_failed"] and q["state"] == [STATE]


def test_authorize_without_login_goes_back_with_error(px):
    client = px[0]
    r = client.get("/api/parallax/authorize", params={"state": STATE, "code_challenge": CHALLENGE},
                   follow_redirects=False)
    q = parse_qs(follow(client, r).query)
    assert q["error"] == ["login_required"]


def test_password_login_checks_secret_and_password(px):
    client = px[0]
    body = {"email": ADMIN_EMAIL, "password": PASSWORD, "ip": "1.2.3.4"}
    assert client.post("/api/parallax/password", json=body).status_code == 401
    r = client.post("/api/parallax/password", headers=PRIVATE, json=body)
    assert r.status_code == 200 and r.json()["user"]["zhihu"] is False
    assert "copylee_user" not in r.cookies
    bad = client.post("/api/parallax/password", headers=PRIVATE, json={**body, "password": "wrong-password"})
    assert bad.status_code == 401 and bad.json()["detail"] == "邮箱或密码错误"
