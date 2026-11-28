"""Week 9: users can delete their account and everything in it (App Store requirement)."""

from sqlmodel import Session, SQLModel, select

from app.db import engine
from app.models import PhotoData, ProgressPhoto, User
from app.routers.users import USER_TABLES
from tests.conftest import ONBOARD, signup

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
PASSWORD = "correct-horse-battery"  # the default in conftest.signup


def _use_the_app(client, h):
    """Leave data in every table: meal, daily log, coach chat + notifications, check-in, workout, photo."""
    items = client.post("/food/parse", json={"text": "2 roti and 1 cup dal"}, headers=h).json()["items"]
    assert client.post("/meals", json={"meal_type": "lunch", "items": items}, headers=h).status_code == 200
    client.post("/track/water", json={"amount": 500}, headers=h)
    client.post("/coach/chat", json={"message": "what should I eat for dinner?"}, headers=h)
    client.post("/checkin", json={"answers": {"energy": 3, "hunger": 3}}, headers=h)
    client.post("/workouts/sessions", json={"focus": "Upper A", "exercises": [
        {"slug": "bench_press", "sets": [{"reps": 8, "weight_kg": 60}]}]}, headers=h)
    assert client.post("/progress-photos", files={"file": ("f.png", PNG, "image/png")}, headers=h).status_code == 200


def _rows(uid: int) -> dict[str, int]:
    with Session(engine) as s:
        counts = {t.__tablename__: len(s.exec(select(t).where(t.user_id == uid)).all()) for t in USER_TABLES}
        photo_ids = [p.id for p in s.exec(select(ProgressPhoto).where(ProgressPhoto.user_id == uid)).all()]
        counts["photodata"] = len([1 for pid in photo_ids if s.get(PhotoData, pid)])
        counts["user"] = 1 if s.get(User, uid) else 0
    return counts


def test_delete_account_erases_everything(client):
    uid, h, _ = signup(client)
    _use_the_app(client, h)
    before = _rows(uid)
    assert before["meal"] and before["workoutplan"] and before["progressphoto"] and before["photodata"]

    r = client.request("DELETE", "/users/me", json={"password": PASSWORD}, headers=h)
    assert r.status_code == 200 and r.json() == {"deleted": True}
    assert all(n == 0 for n in _rows(uid).values()), _rows(uid)


def test_old_token_stops_working(client):
    _uid, h, _ = signup(client)
    client.request("DELETE", "/users/me", json={"password": PASSWORD}, headers=h)
    assert client.get("/users/me", headers=h).status_code == 401


def test_wrong_password_deletes_nothing(client):
    uid, h, _ = signup(client)
    _use_the_app(client, h)
    before = _rows(uid)
    r = client.request("DELETE", "/users/me", json={"password": "not-my-password"}, headers=h)
    # 403, not 401: the app logs you out on any 401
    assert r.status_code == 403
    assert _rows(uid) == before
    assert client.get("/users/me", headers=h).status_code == 200


def test_other_users_are_untouched(client):
    uid_a, h_a, _ = signup(client)
    uid_b, h_b, _ = signup(client)
    _use_the_app(client, h_b)
    before_b = _rows(uid_b)
    client.request("DELETE", "/users/me", json={"password": PASSWORD}, headers=h_a)
    assert _rows(uid_b) == before_b


def test_email_can_sign_up_again(client):
    email = "comeback@example.com"
    _uid, h, _ = signup(client, {**ONBOARD, "email": email})
    client.request("DELETE", "/users/me", json={"password": PASSWORD}, headers=h)
    signup(client, {**ONBOARD, "email": email})


def test_delete_needs_login(client):
    assert client.request("DELETE", "/users/me", json={"password": PASSWORD}).status_code == 401


def test_delete_account_covers_every_table():
    """If someone adds a table with a user_id, deleting an account must erase it too."""
    with_user_id = {t.name for t in SQLModel.metadata.sorted_tables if "user_id" in t.columns}
    assert with_user_id == {t.__tablename__ for t in USER_TABLES}
