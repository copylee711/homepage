from sqlmodel import Session, select
from test_accounts import EMAIL, PASSWORD, signup, site  # noqa: F401
from test_content import ORIGIN, login

from app.models import GameScore


def submit(client, headers, game, score, duration=0):
    return client.post(f"/api/account/games/{game}", json={"score": score, "duration": duration},
                       headers=headers)


def board(client, game):
    response = client.get(f"/api/games/{game}/leaderboard")
    assert response.status_code == 200, response.text
    return response.json()


def test_submit_requires_login_and_csrf(site):  # noqa: F811
    client, _, _, sent = site
    assert submit(client, {"Origin": ORIGIN}, "watermelon", 10).status_code == 401
    assert client.get("/api/account/games").status_code == 401
    assert board(client, "watermelon") == {"items": [], "me": None}
    signup(client, sent)
    assert submit(client, {"Origin": ORIGIN}, "watermelon", 10).status_code == 403


def test_best_only_increases(site):  # noqa: F811
    client, _, _, sent = site
    headers = signup(client, sent)
    assert client.get("/api/account/games").json() == {"watermelon": None, "sheep": None, "dungeon": None, "deadbreak": None, "deadbreak-defense": None, "deadbreak-daily": None}
    assert submit(client, headers, "watermelon", 500).json() == {
        "best": 500, "plays": 1, "improved": True}
    assert submit(client, headers, "watermelon", 300).json() == {
        "best": 500, "plays": 2, "improved": False}
    assert submit(client, headers, "watermelon", 800).json() == {
        "best": 800, "plays": 3, "improved": True}
    assert client.get("/api/account/games").json() == {
        "watermelon": {"best": 800, "detail": 0, "plays": 3}, "sheep": None,
        "dungeon": None, "deadbreak": None, "deadbreak-defense": None, "deadbreak-daily": None}
    result = board(client, "watermelon")
    assert result["items"] == [{"rank": 1, "name": "读者", "avatar": "", "best": 800, "detail": 0}]
    assert result["me"] == {"best": 800, "detail": 0, "plays": 3, "rank": 1}


def test_sheep_tie_prefers_shorter_duration(site):  # noqa: F811
    client, _, _, sent = site
    first = signup(client, sent)
    assert submit(client, first, "sheep", 3, 200).json()["improved"] is True
    assert submit(client, first, "sheep", 3, 250).json()["improved"] is False
    assert submit(client, first, "sheep", 3, 120).json()["improved"] is True
    second = signup(client, sent, "other@163.com")
    assert submit(client, second, "sheep", 3, 150).status_code == 200
    rows = board(client, "sheep")
    assert [(r["rank"], r["detail"]) for r in rows["items"]] == [(1, 120), (2, 150)]
    assert rows["me"]["rank"] == 2
    assert submit(client, second, "sheep", 3, 100).json()["improved"] is True
    rows = board(client, "sheep")
    assert [r["detail"] for r in rows["items"]] == [100, 120]
    assert rows["me"] == {"best": 3, "detail": 100, "plays": 2, "rank": 1}


def test_validation_and_rate_limit(site):  # noqa: F811
    client, _, _, sent = site
    headers = signup(client, sent)
    assert submit(client, headers, "tetris", 1).status_code == 404
    assert client.get("/api/games/tetris/leaderboard").status_code == 404
    assert submit(client, headers, "watermelon", 100_001).status_code == 422
    assert submit(client, headers, "sheep", 501, 10_000).status_code == 422
    assert submit(client, headers, "sheep", 10, 49).status_code == 422
    assert submit(client, headers, "watermelon", -1).status_code == 422
    assert submit(client, headers, "watermelon", 1, 86_401).status_code == 422
    for _ in range(30):
        assert submit(client, headers, "watermelon", 1).status_code == 200
    assert submit(client, headers, "watermelon", 1).status_code == 429


def test_disabled_and_removed_users(site):  # noqa: F811
    client, app, _, sent = site
    headers = signup(client, sent)
    assert submit(client, headers, "watermelon", 900).status_code == 200
    other = signup(client, sent, "other@163.com")
    assert submit(client, other, "watermelon", 100).status_code == 200
    # 得分为 0 的成绩不上榜，但仍计入游玩次数
    third = signup(client, sent, "third@126.com")
    assert submit(client, third, "watermelon", 0).status_code == 200
    assert [r["best"] for r in board(client, "watermelon")["items"]] == [900, 100]
    admin = login(client)
    users = {u["email"]: u["id"] for u in client.get("/api/admin/accounts", headers=admin).json()["users"]}
    assert client.post(f"/api/admin/accounts/users/{users[EMAIL]}/state", json={"disabled": True},
                       headers=admin).status_code == 200
    rows = board(client, "watermelon")["items"]
    assert [(r["rank"], r["best"]) for r in rows] == [(1, 100)]
    assert client.post(f"/api/admin/accounts/users/{users['other@163.com']}/remove",
                       headers=admin).status_code == 200
    assert board(client, "watermelon")["items"] == []
    with Session(app.state.engine) as session:
        owners = {row.user_id for row in session.exec(select(GameScore)).all()}
    assert owners == {users[EMAIL], users["third@126.com"]}


def test_account_delete_removes_scores(site):  # noqa: F811
    client, app, _, sent = site
    headers = signup(client, sent)
    assert submit(client, headers, "sheep", 2, 60).status_code == 200
    assert client.post("/api/account/delete", json={"password": PASSWORD},
                       headers=headers).status_code == 200
    assert board(client, "sheep") == {"items": [], "me": None}
    with Session(app.state.engine) as session:
        assert session.exec(select(GameScore)).all() == []


def test_dungeon_records_floor_and_checks_rate(site):  # noqa: F811
    client, _, _, sent = site
    headers = signup(client, sent)
    def post(score, duration, floor):
        return client.post("/api/account/games/dungeon",
                           json={"score": score, "duration": duration, "floor": floor}, headers=headers)
    assert post(4200, 600, 3).json()["improved"] is True
    assert post(50_000, 10, 2).status_code == 422
    assert post(4000, 600, 9).json()["improved"] is False
    assert board(client, "dungeon")["items"][0] | {"name": "", "avatar": ""} == {
        "rank": 1, "name": "", "avatar": "", "best": 4200, "detail": 3}


def test_deadbreak_modes_and_midnight(site, monkeypatch):  # noqa: F811
    from app import games

    client, _, _, sent = site
    headers = signup(client, sent)
    now = "2026-12-29T15:59:59+00:00"
    monkeypatch.setattr(games, "timestamp", lambda: now)
    day, _ = games.daily_window(now)

    def post(game, score, day=0):
        return client.post(f"/api/account/games/{game}", headers=headers,
                           json={"score": score, "duration": 60, "floor": 7, "day": day})

    assert post("deadbreak", 200).is_success
    assert post("deadbreak", 100).json()["best"] == 200
    assert post("deadbreak-defense", 300).is_success
    assert post(games.DAILY, 400, day).is_success
    assert board(client, "deadbreak")["items"][0]["me"]
    assert board(client, "deadbreak-defense")["me"]["detail"] == 7
    assert board(client, games.DAILY)["me"]["best"] == 400
    now = "2026-12-29T16:00:00+00:00"
    assert board(client, games.DAILY) == {"items": [], "me": None}
    assert client.get("/api/account/games").json()[games.DAILY] is None
    assert post(games.DAILY, 500, day).status_code == 422
    assert post(games.DAILY, 10, day + 1).json() == {"best": 10, "plays": 1, "improved": True}
    assert board(client, "deadbreak")["me"]["best"] == 200


def test_deadbreak_save_is_private_and_conditional(site):  # noqa: F811
    client, _, _, sent = site
    path = "/api/account/deadbreak/save"
    assert client.get(path).status_code == 401
    headers = signup(client, sent)
    body = {"revision": 0, "progress": {"v": 1, "runs": 4, "coins": 82, "upgrades": {"a": 6}}}
    assert client.put(path, json=body, headers={"Origin": ORIGIN}).status_code == 403
    assert client.put(path, json=body, headers=headers).json() == {"revision": 1}
    assert client.put(path, json=body, headers=headers).status_code == 409
    body["revision"] = 1
    assert client.get(path).json() == body
    assert client.put(path, json=body, headers=headers).json() == {"revision": 2}
    assert client.put(path, json=body, headers=headers).status_code == 409
    signup(client, sent, "other@163.com")
    assert client.get(path).json() == {"revision": 0, "progress": None}


def test_heybox_personal_best(site, monkeypatch):  # noqa: F811
    from app import deadbreak, games

    client, _, _, sent = site
    headers = signup(client, sent)
    submit(client, headers, "deadbreak", 200)
    path = "/api/deadbreak/heybox"
    monkeypatch.setattr(deadbreak, "exchange", lambda *_: ("test-player", ""))
    entry = {"game": "deadbreak", "score": 400, "floor": 4}
    data = {"code": "one-time", "player": "wrong", "scores": [entry]}
    assert client.post(path, json=data).status_code == 403
    data["player"] = "test-player"
    assert client.post(path, json=data).status_code == 200
    entry["score"] = 100
    assert client.post(path, json=data).status_code == 200
    result = board(client, "deadbreak")
    assert [r["best"] for r in result["items"]] == [400, 200]
    assert result["me"]["rank"] == 2 and result["items"][1]["me"]
    assert "test-player" not in str(result)
    assert client.get("/api/deadbreak/deadbreak/web-scores").json() == {
        "items": [{"name": "读者", "best": 200, "detail": 0}]}
    assert client.get("/api/deadbreak/sheep/web-scores").status_code == 404
    entry["game"] = games.DAILY
    assert client.post(path, json=data).status_code == 422
    entry["day"] = games.daily_window(games.timestamp())[0]
    assert client.post(path, json=data).status_code == 200
    assert board(client, games.DAILY)["items"][0]["best"] == 100
