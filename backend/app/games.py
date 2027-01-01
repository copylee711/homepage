"""小游戏成绩：登录访客的最高分跨设备同步，并生成公开排行榜。

成绩由浏览器上报，只做上限与限流校验；羊了个羊按通关数计分，同分时用时短者优先。
"""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import and_, func, or_
from sqlmodel import Session, select

from .accounts import record_failure, throttle
from .content import timestamp
from .models import GameScore, User

DAILY = "deadbreak-daily"
DEADBREAK = ("deadbreak", "deadbreak-defense", DAILY)
GAMES = {"watermelon": 100_000, "sheep": 500, "dungeon": 5_000_000}
GAMES.update(dict.fromkeys(DEADBREAK, 2_000_000_000))
GAME_PAGES = [game for game in GAMES if game not in DEADBREAK[1:]]
LEADERBOARD_SIZE = 50
SUBMIT_LIMIT = 30
SECONDS_PER_LEVEL = 5
# 地牢每秒得分的合理上限（含开局余量）
DUNGEON_POINTS_PER_SECOND = 400


def daily_window(now: str) -> tuple[int, str]:
    # 与游戏的北京时间日期序号一致。每人仅保留最近一次挑战日的记录。
    day = int((datetime.fromisoformat(now).timestamp() + 28800) // 86400)
    return day, datetime.fromtimestamp(day * 86400 - 28800, timezone.utc).isoformat()


def require_game(game: str) -> int:
    if game not in GAMES:
        raise HTTPException(404, "游戏不存在")
    return GAMES[game]


def detail_of(game: str, body) -> int:
    if game == "dungeon" or game in DEADBREAK:
        return body.floor
    return body.duration if game == "sheep" else 0


def submit(session: Session, user: User, game: str, body) -> dict:
    cap = require_game(game)
    if body.score > cap:
        raise HTTPException(422, "成绩超出上限")
    if game == "sheep" and body.duration < body.score * SECONDS_PER_LEVEL:
        raise HTTPException(422, "用时不合理")
    if game == "dungeon" and body.score > (body.duration + 30) * DUNGEON_POINTS_PER_SECOND:
        raise HTTPException(422, "用时不合理")
    now = timestamp()
    day, start = daily_window(now)
    if game == DAILY and body.day != day:
        raise HTTPException(422, "今日挑战已更新")
    if game in DEADBREAK and body.score > (body.duration + 30) * 100_000:
        raise HTTPException(422, "用时不合理")
    key = f"game:{user.id}"
    throttle(session, key, SUBMIT_LIMIT, "提交过于频繁，请稍后再试")
    record_failure(session, key)
    row = session.get(GameScore, (user.id, game))
    detail = detail_of(game, body)
    rollover = game == DAILY and row is not None and row.best_at < start
    if rollover:
        row.plays = 0
    improved = row is None or rollover or body.score > row.best or (
        game == "sheep" and body.score == row.best and detail < row.detail
    )
    if row is None:
        row = GameScore(user_id=user.id, game=game, best=0, best_at=now, updated_at=now)
    if improved:
        row.best, row.detail, row.best_at = body.score, detail, now
    row.plays += 1
    row.updated_at = now
    session.add(row)
    session.commit()
    return {"best": row.best, "plays": row.plays, "improved": improved}


def order(game: str):
    keys = [GameScore.best.desc()]
    if game == "sheep":
        keys.append(GameScore.detail.asc())
    return [*keys, GameScore.best_at.asc()]


def leaderboard(session: Session, game: str, user: User | None, *, web_only: bool = False) -> dict:
    require_game(game)
    visible = User.disabled.is_(False)
    if game in DEADBREAK and not web_only:
        visible = or_(visible, GameScore.user_id.startswith("hb:"))
    eligible = [GameScore.game == game, GameScore.best > 0, visible]
    if game == DAILY:
        _, start = daily_window(timestamp())
        eligible.append(GameScore.best_at >= start)
    rows = session.exec(
        select(GameScore, User).outerjoin(User, User.id == GameScore.user_id)
        .where(*eligible)
        .order_by(*order(game), GameScore.user_id).limit(LEADERBOARD_SIZE)
    ).all()
    board = [
        {"rank": index, "name": owner.name if owner else f"幸存者 {score.user_id[-6:]}",
         "avatar": owner.avatar if owner else "", "best": score.best,
         "detail": score.detail}
        for index, (score, owner) in enumerate(rows, start=1)
    ]
    me = None
    mine = session.get(GameScore, (user.id, game)) if user else None
    if mine and game == DAILY and mine.best_at < start:
        mine = None
    if mine and game in DEADBREAK and not mine.best:
        mine = None
    if mine:
        better = GameScore.best > mine.best
        if game == "sheep":
            better = or_(better, and_(GameScore.best == mine.best, GameScore.detail < mine.detail))
        if game in DEADBREAK:
            earlier = or_(GameScore.best_at < mine.best_at, and_(
                GameScore.best_at == mine.best_at, GameScore.user_id < mine.user_id))
            better = or_(better, and_(GameScore.best == mine.best, earlier))
        count = select(func.count()).select_from(GameScore).outerjoin(
            User, User.id == GameScore.user_id
        ).where(*eligible, better)
        me = {"best": mine.best, "detail": mine.detail, "plays": mine.plays,
              "rank": session.exec(count).one() + 1}
        if game in DEADBREAK and me["rank"] <= len(board):
            board[me["rank"] - 1]["me"] = True
    return {"items": board, "me": me}


def mine(session: Session, user: User) -> dict:
    rows = {row.game: row for row in session.exec(
        select(GameScore).where(GameScore.user_id == user.id)
    ).all()}
    if DAILY in rows and rows[DAILY].best_at < daily_window(timestamp())[1]:
        del rows[DAILY]
    return {
        game: {"best": rows[game].best, "detail": rows[game].detail, "plays": rows[game].plays}
        if game in rows else None
        for game in GAMES
    }
