"""Preferences are private to the owner. Trust also needs a host-only browser cookie."""
import secrets
import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import delete, update
from sqlmodel import Session, select

from .accounts import current_user
from .auth import COOKIE, digest
from .models import LoginSession, UserSession

TRUST = "copylee_content_device"
Short = Annotated[str, Field(min_length=1, max_length=40)]
FileKey = Annotated[str, Field(min_length=1, max_length=1024)]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool | None = None
    apps: list[Short] | None = Field(None, max_length=32)
    tools: list[Short] | None = Field(None, max_length=32)
    stars: list[FileKey] | None = Field(None, max_length=100)


def clear_admin(session, uid):
    session.exec(delete(LoginSession).where(LoginSession.user_id == uid))
    session.exec(update(UserSession).where(UserSession.user_id == uid).values(browser=None))


def remember(request, response, session, admin):
    try:
        user, row = current_user(request, session)
    except HTTPException:
        return
    if user.id != admin.user_id or not user.is_admin:
        return
    if request.query_params.get("trust") != "1":
        if row.browser and secrets.compare_digest(
            row.browser["secret"], digest(request.cookies.get(TRUST, ""))
        ):
            row.browser = {**row.browser, "admin": admin.token_hash}
            session.add(row)
            session.commit()
        return
    token = secrets.token_urlsafe(48)
    row.browser = dict(id=secrets.token_hex(16), secret=digest(token),
                       agent=request.headers.get("user-agent", "")[:200],
                       admin=admin.token_hash, csrf=secrets.token_urlsafe(32))
    session.add(row)
    session.commit()
    response.set_cookie(TRUST, token, max_age=max(1, int(row.expires_at - time.time())),
                        secure=request.app.state.settings.secure_cookie, httponly=True,
                        samesite="strict", path="/api")


def trusted_session(request, session):
    # Match registered routes, never raw URL prefixes. Permission and account APIs
    # always require the ordinary short-lived full admin session.
    path = request.scope["route"].path
    allowed = path in {"/api/auth/me", "/api/auth/logout", "/api/admin/preview",
                       "/api/admin/media"}
    if path.startswith("/api/admin/"):
        area = path.split("/")[3]
        allowed |= area in {"posts", "notes", "images", "inbox"}
        allowed |= area in {"site", "repos"} and request.method == "GET"
    token = request.cookies.get(TRUST)
    if not allowed or not token:
        return None
    user, row = current_user(request, session)
    device = row.browser
    if not user.is_admin or not device or not secrets.compare_digest(device["secret"], digest(token)):
        return None
    return LoginSession(token_hash="", user_id=user.id, csrf=device["csrf"],
                        expires_at=row.expires_at)


def forget(session, row):
    if row.browser:
        session.exec(delete(LoginSession).where(
            LoginSession.token_hash == row.browser["admin"], LoginSession.user_id == row.user_id))
        row.browser = None
        session.add(row)


def register(app, database):
    @app.patch("/api/account/dashboard")
    def save(body: Preferences, request: Request, session: Session = Depends(database)):
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        user, _ = current_user(request, session, write=True)
        if body.tools is not None and not user.is_admin:
            raise HTTPException(403, "没有管理权限")
        user.dashboard = {**(user.dashboard or {}), **body.model_dump(exclude_none=True)}
        session.add(user)
        session.commit()
        return user.dashboard

    @app.get("/api/account/browsers")
    def browsers(request: Request, session: Session = Depends(database)):
        user, current = current_user(request, session)
        if not user.is_admin:
            raise HTTPException(403, "没有管理权限")
        return [dict(id=row.browser["id"], agent=row.browser["agent"],
                     current=row is current, expires=row.expires_at)
                for row in session.exec(select(UserSession).where(
                    UserSession.user_id == user.id, UserSession.expires_at > time.time()))
                if row.browser]

    @app.delete("/api/account/browsers/{device_id}")
    def revoke(device_id: str, request: Request, response: Response,
               session: Session = Depends(database)):
        user, current = current_user(request, session, write=True)
        if not user.is_admin:
            raise HTTPException(403, "没有管理权限")
        for row in session.exec(select(UserSession).where(UserSession.user_id == user.id)):
            if row.browser and device_id in {"all", row.browser["id"]}:
                forget(session, row)
                if row is current:
                    response.delete_cookie(TRUST, path="/api")
                    response.delete_cookie(COOKIE, path="/api")
        session.commit()
        return {"ok": True}
