"""Week 12: change password, which also signs out every other device."""

import pytest
from sqlalchemy import delete
from sqlmodel import Session

from app import auth
from app.db import engine
from app.models import LoginAttempt, User
from tests.conftest import ONBOARD, signup

OLD = "correct-horse-battery"  # conftest.signup's default password
NEW = "a-brand-new-password"


@pytest.fixture(autouse=True)
def _no_lockouts():
    with Session(engine) as s:
        s.exec(delete(LoginAttempt))
        s.commit()


def _change(client, h, current=OLD, new=NEW):
    return client.post("/users/me/password", json={"current_password": current, "new_password": new}, headers=h)


def _login(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_change_password_then_log_in_with_the_new_one(client):
    signup(client, {**ONBOARD, "email": "change12@example.com"})
    h = {"Authorization": f"Bearer {_login(client, 'change12@example.com', OLD).json()['access_token']}"}
    r = _change(client, h)
    assert r.status_code == 200 and r.json()["access_token"]
    assert _login(client, "change12@example.com", OLD).status_code == 401
    assert _login(client, "change12@example.com", NEW).status_code == 200


def test_other_devices_are_signed_out_but_this_one_stays_in(client):
    _uid, phone, _ = signup(client, {**ONBOARD, "email": "devices12@example.com"})
    laptop = {"Authorization": f"Bearer {_login(client, 'devices12@example.com', OLD).json()['access_token']}"}
    new_token = _change(client, phone).json()["access_token"]
    assert client.get("/users/me", headers=laptop).status_code == 401  # old token: signed out
    assert client.get("/users/me", headers=phone).status_code == 401   # even the one that asked
    assert client.get("/users/me", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200


def test_wrong_current_password_changes_nothing(client):
    _uid, h, _ = signup(client, {**ONBOARD, "email": "wrong12@example.com"})
    r = _change(client, h, current="not-it-at-all")
    assert r.status_code == 403  # not 401, which would sign the app out
    assert client.get("/users/me", headers=h).status_code == 200
    assert _login(client, "wrong12@example.com", OLD).status_code == 200


def test_new_password_rules(client):
    _uid, h, _ = signup(client, {**ONBOARD, "email": "rules12@example.com"})
    assert _change(client, h, new="short").status_code == 422
    assert _change(client, h, new=OLD).status_code == 422  # must actually change


def test_guessing_the_current_password_gets_locked_out(client):
    _uid, h, _ = signup(client, {**ONBOARD, "email": "guess12@example.com"})
    for _ in range(5):
        assert _change(client, h, current="guess-guess").status_code == 403
    assert _change(client, h).status_code == 429  # even the right one, until the window passes


def test_other_users_stay_signed_in(client):
    _a, h_a, _ = signup(client, {**ONBOARD, "email": "a12@example.com"})
    _b, h_b, _ = signup(client, {**ONBOARD, "email": "b12@example.com"})
    _change(client, h_a)
    assert client.get("/users/me", headers=h_b).status_code == 200


def test_tokens_from_before_versions_still_work(client):
    uid, _h, _ = signup(client, {**ONBOARD, "email": "legacy12@example.com"})
    from datetime import datetime, timedelta, timezone

    import jwt  # a token shaped like the ones issued before this week: no "ver" claim
    now = datetime.now(timezone.utc)
    old_style = jwt.encode({"sub": str(uid), "iat": now, "exp": now + timedelta(days=1)}, auth._secret(), algorithm="HS256")
    assert client.get("/users/me", headers={"Authorization": f"Bearer {old_style}"}).status_code == 200


def test_needs_login(client):
    assert client.post("/users/me/password", json={"current_password": OLD, "new_password": NEW}).status_code == 401


def test_token_version_is_not_exposed(client):
    _uid, h, _ = signup(client, {**ONBOARD, "email": "hidden12@example.com"})
    me = client.get("/users/me", headers=h).json()
    assert "password_hash" not in me and "token_version" not in me
    with Session(engine) as s:
        assert s.get(User, me["id"]).token_version == 0
