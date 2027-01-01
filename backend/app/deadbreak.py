"""Account progress and automatic import of a player's own Heybox bests."""
import hashlib
import json
import os
from typing import Literal

import httpx
from fastapi import HTTPException, Request
from pydantic import Field
from sqlalchemy import update
from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session

from . import accounts, games
from .content import timestamp
from .models import DeadbreakSave, GameScore
from .schemas import StrictModel

APP_ID = "01a29bc6-5e39-7d50-a12c-dfbf1e0a2819"
OPENAPI = "https://api.xiaoheihe.cn/user_miniprogram/openapi/v1"


class SaveWrite(StrictModel):
    revision: int = Field(ge=0, lt=2**53)
    progress: dict


def read_save(session: Session, uid: str):
    row = session.get(DeadbreakSave, uid)
    return {"revision": row.revision, "progress": row.progress} if row else {
        "revision": 0, "progress": None}


def write_save(session: Session, uid: str, body: SaveWrite):
    data = body.progress
    if data.get("v") != 1 or len(json.dumps(data)) > 65536 or not all(
        type(data.get(k)) is int and 0 <= data[k] < 2**53 for k in ("coins", "runs")
    ) or not isinstance(data.get("upgrades"), dict):
        raise HTTPException(422, "无效的游戏进度")
    values = {"progress": data, "revision": body.revision + 1}
    if body.revision:
        stmt = update(DeadbreakSave).where(
            DeadbreakSave.user_id == uid, DeadbreakSave.revision == body.revision
        ).values(**values)
    else:
        stmt = insert(DeadbreakSave).values(user_id=uid, **values).on_conflict_do_nothing()
    if session.execute(stmt).rowcount != 1:
        session.rollback()
        raise HTTPException(409, "另一设备已更新进度")
    session.commit()
    return {"revision": body.revision + 1}


class Best(StrictModel):
    game: Literal["deadbreak", "deadbreak-defense", "deadbreak-daily"]
    score: int = Field(gt=0, le=2_000_000_000)
    floor: int = Field(ge=0, le=1000)
    day: int = Field(default=0, ge=0, le=999999)


class Exchange(StrictModel):
    code: str = Field(min_length=1, max_length=2048)
    player: str = Field(default="", max_length=256)
    scores: list[Best] = Field(default_factory=list, max_length=3)
    nickname: bool = False


def exchange(code: str, nickname: bool):
    secret = os.getenv("COPYLEE_HEYBOX_SECRET")
    if not secret:
        raise HTTPException(503, "跨平台同步尚未开放")
    try:
        with httpx.Client(timeout=5) as client:
            response = client.post(
                OPENAPI + "/oauth/token", auth=(APP_ID, secret),
                json={"grant_type": "authorization_code", "code": code})
            if response.status_code == 400:
                raise HTTPException(401, "请重新授权")
            token = response.raise_for_status().json()
            player = token["identity"]["app_user_id"]
            if not isinstance(player, str) or not player:
                raise ValueError
            if not nickname:
                return player, ""
            profile = client.get(OPENAPI + "/user", headers={
                "Authorization": "Bearer " + token["access_token"]}).raise_for_status().json()
            if profile["app_user_id"] != player:
                raise ValueError
            return player, profile.get("nickname", "")
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        raise HTTPException(502, "小黑盒身份验证暂不可用") from None


def sync(session: Session, request: Request, body: Exchange):
    key = "hb-login:" + accounts.digest(accounts.client_ip(request))
    accounts.throttle(session, key, 120, "请求过于频繁")
    accounts.record_failure(session, key)
    player, nickname = exchange(body.code, body.nickname)
    if body.nickname:
        return {"nickname": nickname}
    if not body.scores or player != body.player:
        raise HTTPException(403, "请确认当前账号")
    uid = "hb:" + hashlib.sha256((APP_ID + player).encode()).hexdigest()
    now = timestamp()
    day, start = games.daily_window(now)
    for item in body.scores:
        better = GameScore.best < item.score
        if item.game == games.DAILY:
            if item.day != day or item.score >= 100_000_000:
                raise HTTPException(422, "今日挑战成绩已失效")
            better = better | (GameScore.best_at < start)
        values = dict(best=item.score, detail=item.floor, best_at=now, updated_at=now)
        stmt = insert(GameScore).values(user_id=uid, game=item.game, plays=1, **values)
        session.execute(stmt.on_conflict_do_update(
            index_elements=["user_id", "game"], set_=values, where=better))
    session.commit()
    return {"alias": "幸存者 " + uid[-6:]}
