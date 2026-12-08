"""Parallax（parallax.copylee.cn）的一方登录：主站账户在 Parallax 里使用，用户不经过主站页面。

两条路：
1. 知乎登录：Parallax → /authorize?provider=zhihu → 知乎授权 → 主站回调建立会话 → /authorize 签发一次性授权码
   → Parallax 回调用授权码 + PKCE 校验串到 /exchange 换回用户信息。中间只有跳转，没有主站页面。
2. 邮箱密码：Parallax 自己的登录表单，Parallax 后端凭应用密钥调 /password 核验，主站不签发会话。
Parallax 只拿到账户 ID、昵称和头像，自己维护会话与额度；不共享主站 Cookie。
3. 绑定知乎（已用邮箱登录的人）：Parallax 后端凭应用密钥调 /link 取一次性绑定票据 → 知乎授权 → 主站回调
   把知乎身份写进授权码 → Parallax 换码时才真正绑定；原先知乎登录自动建的占位账户并进来并停用。
从 Parallax 发起的知乎登录不签发主站会话，授权码不挂主站会话（session_hash 为空）。
"""

import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlmodel import Session, select

from . import accounts, audit, zhihu_oauth
from .accounts import DUMMY_HASH, record_failure, second_factor, throttle, verify_password
from .auth import digest
from .models import LoginAttempt, User, UserChallenge, UserSession, ZhihuIdentity

router = APIRouter(prefix="/api/parallax", tags=["parallax-sso"])
STATE = r"^[A-Za-z0-9_-]+$"
CHALLENGE = r"^[A-Za-z0-9_-]{43}$"


def database(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


def settings_for(request):
    settings = request.app.state.settings
    if not settings.parallax_url or len(settings.parallax_client_secret) < 32:
        raise HTTPException(503, "Parallax 登录尚未配置")
    return settings


def client(request):
    settings = settings_for(request)
    supplied = request.headers.get("x-parallax-client-secret", "")
    if not secrets.compare_digest(supplied.encode(), settings.parallax_client_secret.encode()):
        raise HTTPException(401, "应用认证失败")
    return settings


def identity(session, settings, user: User) -> dict:
    zhihu = session.exec(select(ZhihuIdentity).where(ZhihuIdentity.user_id == user.id)).first()
    avatar = user.avatar or ""
    if avatar.startswith("/"):
        avatar = settings.site_url + avatar
    return {"id": user.id, "name": user.name, "avatar": avatar or (zhihu.avatar if zhihu else ""),
            "zhihu": bool(zhihu)}


def back(settings, **params) -> RedirectResponse:
    return RedirectResponse(settings.parallax_url + "/auth/callback?" + urlencode(params), status_code=302,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


def issue_code(session, user_id: str, pkce: str, parent: str = "", **extra) -> str:
    code = secrets.token_urlsafe(32)
    session.exec(delete(UserChallenge).where(UserChallenge.kind == "parallax-sso",
                                            UserChallenge.expires_at <= time.time()))
    session.add(UserChallenge(id=digest(code), kind="parallax-sso", user_id=user_id, session_hash=parent,
                              expires_at=time.time() + 60, challenge=json.dumps({"pkce": pkce, **extra})))
    return code


def hand_back(settings, session, user_id: str, state: str, pkce: str, cookie: tuple[str, str] | None = None,
              **extra) -> RedirectResponse:
    """知乎回调后直接给 Parallax 签授权码跳回去（不签发主站会话）。"""
    if not (20 <= len(state) <= 128 and re.match(STATE, state)) or not re.match(CHALLENGE, pkce):
        session.commit()
        return zhihu_oauth.page("登录请求不完整，请回到 Parallax 重新登录。")
    code = issue_code(session, user_id, pkce, **extra)
    session.commit()
    response = back(settings, code=code, state=state)
    if cookie:
        response.delete_cookie(cookie[0], path=cookie[1])
    return response


class Link(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    state: str = Field(min_length=20, max_length=128, pattern=STATE)
    code_challenge: str = Field(pattern=CHALLENGE)


@router.post("/link")
def link(body: Link, request: Request, session: Session = Depends(database)):
    """为已登录 Parallax 的账户发一张绑定知乎的一次性票据（10 分钟）。"""
    settings = client(request)
    if not zhihu_oauth.enabled(settings):
        raise HTTPException(503, "知乎登录暂时不可用")
    user = session.get(User, body.user_id)
    if not user or user.disabled:
        raise HTTPException(401, "登录已失效，请重新登录")
    if session.exec(select(ZhihuIdentity).where(ZhihuIdentity.user_id == user.id)).first():
        raise HTTPException(409, "这个账户已经绑定了知乎。")
    key = "parallax-link:" + digest(user.id)
    throttle(session, key, 10, "绑定请求过多，请 15 分钟后再试")
    ticket = secrets.token_urlsafe(32)
    session.exec(delete(UserChallenge).where(UserChallenge.kind == "parallax-link",
                                            UserChallenge.expires_at <= time.time()))
    session.add(UserChallenge(id=digest(ticket), kind="parallax-link", user_id=user.id, session_hash="",
                              expires_at=time.time() + zhihu_oauth.TTL,
                              challenge=json.dumps({"state": body.state, "pkce": body.code_challenge})))
    record_failure(session, key)
    session.commit()
    return {"url": settings.site_url + zhihu_oauth.PATH + "/start?" + urlencode({"link": ticket})}


@router.get("/authorize")
def authorize(request: Request,
              state: str = Query(min_length=20, max_length=128, pattern=STATE),
              code_challenge: str = Query(pattern=r"^[A-Za-z0-9_-]{43}$"),
              provider: str = Query(default="", max_length=16),
              session: Session = Depends(database)):
    settings = settings_for(request)
    here = "/api/parallax/authorize?" + urlencode({"state": state, "code_challenge": code_challenge})
    if provider == "zhihu":
        # 每次都真的走一遍知乎：用户点的是「知乎登录」，就不能悄悄沿用主站的邮箱账户。
        if not zhihu_oauth.enabled(settings):
            return back(settings, state=state, error="zhihu_unavailable")
        return RedirectResponse("/api/account/zhihu/start?" + urlencode({"next": here}), status_code=302,
                                headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    try:
        user, parent = accounts.current_user(request, session)
    except HTTPException as exc:
        if exc.status_code != 401:
            raise
        return back(settings, state=state, error="login_required")
    key = "parallax-sso:" + digest(user.id)
    throttle(session, key, 30, "登录请求过多，请稍后重试")
    code = issue_code(session, user.id, code_challenge, parent.token_hash)
    record_failure(session, key)
    audit.record("parallax.authorize", request, user=user.id, ok=True)
    return back(settings, code=code, state=state)


class Exchange(BaseModel):
    code: str = Field(min_length=20, max_length=128)
    verifier: str = Field(min_length=43, max_length=128, pattern=STATE)


@router.post("/exchange")
def exchange(body: Exchange, request: Request, session: Session = Depends(database)):
    settings = client(request)
    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    row = session.get(UserChallenge, digest(body.code))
    if not row or row.kind != "parallax-sso" or row.expires_at <= time.time():
        raise HTTPException(400, "授权码已失效")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(body.verifier.encode()).digest())
    if not secrets.compare_digest(json.loads(row.challenge)["pkce"], challenge.rstrip(b"=").decode()):
        raise HTTPException(400, "授权码校验失败")
    data = json.loads(row.challenge)
    user = session.get(User, row.user_id)
    session.delete(row)
    if row.session_hash:  # 主站会话签出的码：那个会话还得有效
        parent = session.get(UserSession, row.session_hash)
        if not parent or parent.user_id != row.user_id or parent.expires_at <= time.time():
            session.commit()
            raise HTTPException(401, "登录已失效，请重新登录")
    if not user or user.disabled:
        session.commit()
        raise HTTPException(401, "登录已失效，请重新登录")
    merged = None
    if data.get("zhihu"):  # 绑定知乎：凭 PKCE 校验串换码这一步才真正改绑定
        try:
            merged = zhihu_oauth.bind(session, user, data["zhihu"])
        except HTTPException:
            session.commit()  # 授权码照样作废
            raise
        audit.record("account.zhihu_link", request, user=user.id, ok=True)
    session.commit()
    audit.record("parallax.session", request, user=user.id, ok=True)
    return {"user": identity(session, settings, user), "merged_from": merged}


class Password(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    otp: str = Field(default="", max_length=80)
    ip: str = Field(default="", max_length=64)  # Parallax 看到的用户 IP，只用于限流


@router.post("/password")
def password(body: Password, request: Request, session: Session = Depends(database)):
    """与主站登录同样的密码、限流和两步验证规则，但不签发主站会话。"""
    settings = client(request)
    email = body.email.strip().lower()
    keys = (f"user:{digest(email)}", f"parallax-ip:{digest(body.ip or 'unknown')}")
    throttle(session, keys[0], 5, "登录失败次数过多，请 15 分钟后再试")
    throttle(session, keys[1], 20, "登录失败次数过多，请 15 分钟后再试")
    user = session.exec(select(User).where(User.email == email)).first()
    valid = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if not user or not valid:
        record_failure(session, *keys)
        raise HTTPException(401, "邮箱或密码错误")
    if user.disabled:
        raise HTTPException(403, "账户已被停用")
    second_factor(request, session, user, body.otp, keys)
    session.exec(delete(LoginAttempt).where(LoginAttempt.key == keys[0]))
    session.commit()
    audit.record("parallax.password_login", request, user=user.id, ok=True)
    return {"user": identity(session, settings, user)}
