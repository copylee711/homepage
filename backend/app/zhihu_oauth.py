"""知乎登录：用知乎账号登录主站，首次登录自动创建主站账户。

知乎的授权回调不带回 state（实测只带 authorization_code），因此发起时下发一个一次性、
HttpOnly 的浏览器 Cookie，回调时凭它找到发起记录并立即作废；没有这个 Cookie 的回调一律拒绝。
知乎的 OAuth 令牌只用来读一次用户信息，不落库、不写日志。
首次登录创建的账户没有可用的密码和邮箱（占位邮箱无法收信），之后可在账户设置里改用邮箱登录。

从 Parallax 发起的知乎登录不签发主站会话，直接为 Parallax 签一次性授权码；绑定模式（link）下
知乎身份先写进授权码，等 Parallax 凭 PKCE 校验串换码时才真正绑定（见 parallax_sso）。
"""

import html
import json
import secrets
import time
import uuid
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import delete
from sqlmodel import Session, select

from . import accounts, audit
from .auth import digest
from .content import timestamp
from .github_oauth import safe_next
from .models import User, UserChallenge, UserSession, ZhihuIdentity

router = APIRouter(prefix="/api/account/zhihu", tags=["account"])
COOKIE = "copylee_zhihu"
PATH = "/api/account/zhihu"
TTL = 600
AUTHORIZE = "https://openapi.zhihu.com/authorize"
TOKEN = "https://openapi.zhihu.com/access_token"
PROFILE = "https://openapi.zhihu.com/user"
EMAIL_DOMAIN = "zhihu.users.copylee.cn"


def database(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


def enabled(settings) -> bool:
    return bool(settings.zhihu_app_id and settings.zhihu_app_key)


def callback(settings) -> str:
    return settings.site_url + PATH + "/callback"


def page(message: str, status: int = 400) -> HTMLResponse:
    body = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            "<title>知乎登录</title><body style='font-family:system-ui,sans-serif;max-width:30rem;"
            "margin:18vh auto;padding:0 1rem;line-height:1.7;color:#2b2b2b'>"
            f"<h2 style='font-weight:600'>知乎登录没有完成</h2><p>{html.escape(message)}</p>"
            "<p><a href='/account'>返回 copylee.cn 账户</a></p></body>")
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def fail(settings, destination: str, message: str, status: int = 400):
    """从 Parallax 发起的登录，出错时带着说明跳回 Parallax，不停在主站页面。"""
    if settings.parallax_url and destination.startswith("/api/parallax/authorize?"):
        state = parse_qs(urlsplit(destination).query).get("state", [""])[0]
        return RedirectResponse(settings.parallax_url + "/auth/callback?" + urlencode(
            {"state": state, "error": "zhihu_failed", "message": message}), status_code=302,
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    return page(message, status)


def unwrap(data):
    """知乎接口有时把结果包在 data 里，并用业务字段 code=20000 表示成功。"""
    if isinstance(data, dict) and isinstance(data.get("data"), dict):
        return data["data"]
    return data


def fetch_identity(settings, code: str) -> dict:
    """换令牌并读取用户信息。错误里不带任何上游响应正文或令牌。"""
    try:
        with httpx.Client(timeout=15, follow_redirects=False) as client:
            result = client.post(TOKEN, data={
                "app_id": settings.zhihu_app_id, "app_key": settings.zhihu_app_key,
                "grant_type": "authorization_code", "redirect_uri": callback(settings), "code": code,
            })
            result.raise_for_status()
            token = unwrap(result.json()).get("access_token")
            if not isinstance(token, str) or not token:
                raise ValueError("missing token")
            result = client.get(PROFILE, headers={"Authorization": f"Bearer {token}"})
            result.raise_for_status()
            user = unwrap(result.json())
            uid = user.get("uid")
            if type(uid) is not int or uid <= 0:  # Python 的 json 无损解析超出 2^53 的整数
                raise ValueError("invalid identity")
            avatar = str(user.get("avatar_path") or "")
            return {"id": str(uid), "name": str(user.get("fullname") or "知乎用户").strip()[:40] or "知乎用户",
                    "avatar": avatar if avatar.startswith("https://") else ""}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        raise HTTPException(502, "暂时无法完成知乎验证，请重新登录") from None


def placeholder(user: User | None) -> bool:
    """知乎登录自动建的账户：占位邮箱、没有用户自己设的密码。"""
    return bool(user and user.email.endswith("@" + EMAIL_DOMAIN))


def bind(session, user: User, identity: dict) -> str | None:
    """把知乎身份绑到 user。原先绑在自动建的占位账户上时改绑过来，停用旧账户并返回它的 ID。"""
    binding = session.get(ZhihuIdentity, identity["id"])
    if binding and binding.user_id == user.id:
        binding.name, binding.avatar = identity["name"], identity["avatar"]
        session.add(binding)
        return None
    if session.exec(select(ZhihuIdentity).where(ZhihuIdentity.user_id == user.id)).first():
        raise HTTPException(409, "这个账户已经绑定了另一个知乎账号。")
    if not binding:
        session.add(ZhihuIdentity(zhihu_id=identity["id"], user_id=user.id, name=identity["name"],
                                  avatar=identity["avatar"], created_at=timestamp()))
        return None
    old = session.get(User, binding.user_id)
    if old is not None and not placeholder(old):
        raise HTTPException(409, "这个知乎账号已经绑定了另一个 copylee.cn 账户，请先在那边解除绑定。")
    binding.user_id, binding.name, binding.avatar = user.id, identity["name"], identity["avatar"]
    session.add(binding)
    if old is None:
        return None
    old.disabled = True
    session.add(old)
    session.exec(delete(UserSession).where(UserSession.user_id == old.id))
    return old.id


@router.get("/start")
def start(request: Request, next: str = Query(default="", max_length=2048),
          link: str = Query(default="", max_length=128), session: Session = Depends(database)):
    settings = request.app.state.settings
    if not enabled(settings):
        return page("知乎登录尚未配置。", 503)
    if link:  # Parallax 的绑定票据：只确认它有效，到回调时再作废
        ticket = session.get(UserChallenge, digest(link))
        if not ticket or ticket.kind != "parallax-link" or ticket.expires_at <= time.time():
            return page("绑定请求已过期，请回到 Parallax 重新点「绑定知乎」。")
        next = "/api/parallax/authorize?" + urlencode({"state": json.loads(ticket.challenge)["state"]})
    ip_key = "zhihu-start:" + digest(accounts.client_ip(request))
    try:
        accounts.throttle(session, ip_key, 30, "请求过多，请 15 分钟后再试")
    except HTTPException as exc:
        return page(str(exc.detail), exc.status_code)
    browser = secrets.token_urlsafe(32)
    session.exec(delete(UserChallenge).where(UserChallenge.kind == "zhihu",
                                            UserChallenge.expires_at <= time.time()))
    session.add(UserChallenge(id=digest(browser), kind="zhihu", user_id="", session_hash="",
                              challenge=json.dumps({"next": next if link else safe_next(next, settings),
                                                   "link": link}),
                              expires_at=time.time() + TTL))
    accounts.record_failure(session, ip_key)  # 发起次数都计入，成功的也算
    session.commit()
    url = AUTHORIZE + "?" + urlencode({"redirect_uri": callback(settings),
                                       "app_id": settings.zhihu_app_id, "response_type": "code"})
    response = RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    response.set_cookie(COOKIE, browser, max_age=TTL, httponly=True,
                        secure=settings.secure_cookie, samesite="lax", path=PATH)
    return response


@router.get("/callback")
def complete(request: Request, authorization_code: str = Query(default="", max_length=1024),
             code: str = Query(default="", max_length=1024), session: Session = Depends(database)):
    settings = request.app.state.settings
    if not enabled(settings):
        return page("知乎登录尚未配置。", 503)
    browser = request.cookies.get(COOKIE, "")
    row = session.get(UserChallenge, digest(browser)) if browser else None
    if not row or row.kind != "zhihu" or row.expires_at <= time.time():
        return page("登录请求已过期，或不是从本浏览器发起的。请回到原页面重新点「知乎登录」。")
    data = json.loads(row.challenge)
    destination = data.get("next") or "/account"
    session.delete(row)  # 一次性：无论成败都作废
    session.commit()
    grant = authorization_code or code
    if not grant:
        return fail(settings, destination, "知乎没有返回授权结果，可能是取消了授权。")
    try:
        identity = fetch_identity(settings, grant)
    except HTTPException as exc:
        return fail(settings, destination, str(exc.detail), exc.status_code)

    from . import parallax_sso
    if data.get("link"):
        ticket = session.get(UserChallenge, digest(data["link"]))
        if not ticket or ticket.kind != "parallax-link" or ticket.expires_at <= time.time():
            return fail(settings, destination, "绑定请求已过期，请重新点「绑定知乎」。")
        target, pkce = ticket.user_id, json.loads(ticket.challenge)
        session.delete(ticket)
        return parallax_sso.hand_back(settings, session, target, pkce["state"], pkce["pkce"],
                                      zhihu=identity, cookie=(COOKIE, PATH))
    to_parallax = settings.parallax_url and destination.startswith("/api/parallax/authorize?")

    binding = session.get(ZhihuIdentity, identity["id"])
    if binding:
        user = session.get(User, binding.user_id)
        if user is None or user.disabled:
            return fail(settings, destination, "这个账户已被停用。", 403)
        if user.totp_secret and not to_parallax:
            return fail(settings, destination, "这个账户开启了两步验证，请改用邮箱密码登录。", 403)
        binding.name, binding.avatar = identity["name"], identity["avatar"]
        session.add(binding)
    else:
        if not accounts.config(session)["registrationOpen"]:
            return fail(settings, destination, "copylee.cn 暂未开放注册。", 403)
        user_id = uuid.uuid4().hex
        user = User(id=user_id, email=f"zhihu-{identity['id']}@{EMAIL_DOMAIN}", name=identity["name"],
                    password_hash=accounts.hash_password(secrets.token_urlsafe(32)), created_at=timestamp())
        session.add(user)
        session.flush()
        session.add(ZhihuIdentity(zhihu_id=identity["id"], user_id=user_id, name=identity["name"],
                                  avatar=identity["avatar"], created_at=timestamp()))
        audit.record("account.zhihu_register", request, user=user_id, ok=True)
    if to_parallax:
        # 只为 Parallax 签授权码，不签发主站会话：开了两步验证的账户也只是进 Parallax
        query = parse_qs(urlsplit(destination).query)
        session.commit()
        audit.record("account.zhihu_login", request, user=user.id, ok=True)
        return parallax_sso.hand_back(settings, session, user.id, query.get("state", [""])[0],
                                      query.get("code_challenge", [""])[0], cookie=(COOKIE, PATH))
    response = RedirectResponse(destination, status_code=302, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    accounts.issue(request, response, session, user)
    response.delete_cookie(COOKIE, path=PATH)
    audit.record("account.zhihu_login", request, user=user.id, ok=True)
    return response
