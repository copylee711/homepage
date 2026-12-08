"""SyncBoard app logins for the relay (relay.copylee.cn).

Device-code flow: the relay (holding ``syncboard_client_secret``) starts a login for an app,
the app opens ``/account?device=<code>`` in a browser, the signed-in user confirms it there, and
the relay's poll then receives a long-lived token for that app. Tokens are independent of the
browser session (an app stays signed in for months), are listed and revocable in 账户设置, and
are dropped when the password changes or the account is disabled or deleted.
"""

import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlmodel import Session, select

from . import accounts, audit
from .auth import digest
from .models import SyncboardLink, SyncboardToken, User

client_router = APIRouter(prefix="/api/syncboard", tags=["syncboard"])
user_router = APIRouter(prefix="/api/account/syncboard", tags=["syncboard"])

LINK_TTL = 600
POLL_INTERVAL = 3
# No ambiguous letters (I/O/0/1) or vowels, so codes are easy to read and never spell words.
CODE_ALPHABET = "BCDFGHJKLMNPQRSTVWXZ"
MAX_TOKENS = 20
LAST_USED_STEP = 3600


def database(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


def client(request: Request):
    secret = request.app.state.settings.syncboard_client_secret
    if len(secret) < 32:
        raise HTTPException(503, "SyncBoard 登录尚未配置")
    supplied = request.headers.get("x-syncboard-client-secret", "")
    if not secrets.compare_digest(supplied.encode(), secret.encode()):
        raise HTTPException(401, "应用认证失败")


def normalize_code(code: str) -> str:
    return "".join(c for c in code.upper() if c in CODE_ALPHABET)


def show_code(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


class Start(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    platform: str = Field(pattern=r"^(windows|android)$")


class DeviceCode(BaseModel):
    device_code: str = Field(min_length=20, max_length=128)


class Token(BaseModel):
    token: str = Field(min_length=20, max_length=128)


class Decision(BaseModel):
    code: str = Field(min_length=8, max_length=16)
    approve: bool


class DeviceId(BaseModel):
    id: str = Field(min_length=1, max_length=64)


@client_router.post("/link/start")
def start(body: Start, request: Request, session: Session = Depends(database)):
    client(request)
    now = time.time()
    session.exec(delete(SyncboardLink).where(SyncboardLink.expires_at <= now))
    device_code = secrets.token_urlsafe(32)
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        if not session.exec(select(SyncboardLink).where(SyncboardLink.user_code == code)).first():
            break
    session.add(SyncboardLink(device_hash=digest(device_code), user_code=code, name=body.name.strip(),
                              platform=body.platform, expires_at=now + LINK_TTL))
    session.commit()
    site = request.app.state.settings.site_url
    return {"device_code": device_code, "user_code": show_code(code),
            "url": f"{site}/account?device={show_code(code)}",
            "expires_in": LINK_TTL, "interval": POLL_INTERVAL}


@client_router.post("/link/poll")
def poll(body: DeviceCode, request: Request, session: Session = Depends(database)):
    client(request)
    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    link = session.get(SyncboardLink, digest(body.device_code))
    if not link or link.expires_at <= time.time():
        raise HTTPException(410, "登录请求已过期，请重新登录")
    if link.denied:
        session.delete(link)
        session.commit()
        raise HTTPException(403, "已在网页上拒绝这次登录")
    if not link.user_id:
        return JSONResponse({"pending": True}, status_code=202)
    user = session.get(User, link.user_id)
    session.delete(link)
    if not user or user.disabled:
        session.commit()
        raise HTTPException(403, "账户不可用")
    # Keep the newest logins; an account rarely needs this many apps.
    rows = session.exec(select(SyncboardToken).where(SyncboardToken.user_id == user.id)
                        .order_by(SyncboardToken.last_used.desc())).all()
    for old in rows[MAX_TOKENS - 1:]:
        session.delete(old)
    token = secrets.token_urlsafe(48)
    now = time.time()
    session.add(SyncboardToken(id=secrets.token_hex(8), token_hash=digest(token), user_id=user.id,
                               name=link.name, platform=link.platform, created_at=now, last_used=now))
    session.commit()
    audit.record("syncboard.login", request, user=user.id, ok=True)
    return {"token": token, "user": {"id": user.id, "name": user.name, "email": user.email}}


@client_router.post("/introspect")
def introspect(body: Token, request: Request, session: Session = Depends(database)):
    client(request)
    row = session.exec(select(SyncboardToken).where(SyncboardToken.token_hash == digest(body.token))).first()
    user = session.get(User, row.user_id) if row else None
    if not row or not user or user.disabled:
        raise HTTPException(401, "SyncBoard 登录已失效，请重新登录")
    now = time.time()
    if now - row.last_used > LAST_USED_STEP:
        row.last_used = now
        session.add(row)
        session.commit()
    return {"user": {"id": user.id, "name": user.name, "email": user.email}, "admin": user.is_admin,
            "device": {"id": row.id, "name": row.name, "platform": row.platform}}


@client_router.post("/revoke")
def revoke(body: Token, request: Request, session: Session = Depends(database)):
    client(request)
    session.exec(delete(SyncboardToken).where(SyncboardToken.token_hash == digest(body.token)))
    session.commit()
    return {"ok": True}


def pending_link(session: Session, code: str) -> SyncboardLink:
    link = session.exec(select(SyncboardLink).where(SyncboardLink.user_code == normalize_code(code))).first()
    if not link or link.expires_at <= time.time() or link.user_id or link.denied:
        raise HTTPException(404, "登录码无效或已过期，请在 SyncBoard 里重新点「登录」")
    return link


@user_router.get("/link")
def link_info(code: str, request: Request, session: Session = Depends(database)):
    accounts.current_user(request, session)
    accounts.throttle(session, "syncboard-link:" + accounts.client_ip(request), 10, "尝试次数过多，请稍后再试")
    try:
        link = pending_link(session, code)
    except HTTPException:
        accounts.record_failure(session, "syncboard-link:" + accounts.client_ip(request))
        session.commit()
        raise
    return {"code": show_code(link.user_code), "name": link.name, "platform": link.platform,
            "expires_at": link.expires_at}


@user_router.post("/link")
def decide(body: Decision, request: Request, session: Session = Depends(database)):
    user, _ = accounts.current_user(request, session, write=True)
    link = pending_link(session, body.code)
    if body.approve:
        link.user_id = user.id
    else:
        link.denied = True
    session.add(link)
    session.commit()
    return {"ok": True}


@user_router.get("/devices")
def devices(request: Request, session: Session = Depends(database)):
    user, _ = accounts.current_user(request, session)
    rows = session.exec(select(SyncboardToken).where(SyncboardToken.user_id == user.id)
                        .order_by(SyncboardToken.last_used.desc())).all()
    return {"items": [{"id": r.id, "name": r.name, "platform": r.platform,
                       "created_at": r.created_at, "last_used": r.last_used} for r in rows]}


@user_router.post("/devices/revoke")
def revoke_device(body: DeviceId, request: Request, session: Session = Depends(database)):
    user, _ = accounts.current_user(request, session, write=True)
    session.exec(delete(SyncboardToken).where(SyncboardToken.user_id == user.id,
                                              SyncboardToken.id == body.id))
    session.commit()
    return {"ok": True}
