"""Week 10: the login lockout lives in the database, so it survives restarts and server sleeps."""

import time

import pytest
from sqlalchemy import delete
from sqlmodel import Session, select

from app import auth
from app.db import engine
from app.models import LoginAttempt
from tests.conftest import ONBOARD, signup

GOOD = "correct-horse-battery"  # conftest.signup's default password


@pytest.fixture(autouse=True)
def _empty_attempts_table():
    """Tests share one database; start each of these with no failed logins on record."""
    with Session(engine) as s:
        s.exec(delete(LoginAttempt))
        s.commit()


def _login(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password})


def _attempts() -> list[LoginAttempt]:
    with Session(engine) as s:
        return s.exec(select(LoginAttempt)).all()


def test_lockout_is_stored_in_the_database(client):
    signup(client, {**ONBOARD, "email": "brute10@example.com"})
    for _ in range(5):
        assert _login(client, "brute10@example.com", "guess-guess").status_code == 401
    assert len(_attempts()) == 5
    # Nothing is kept in server memory any more, so a restart (or a free-tier sleep) can't reset it.
    assert not hasattr(auth, "_fails")
    assert _login(client, "brute10@example.com", GOOD).status_code == 429


def test_lockout_ends_after_15_minutes(client):
    signup(client, {**ONBOARD, "email": "patient10@example.com"})
    old = time.time() - 16 * 60
    with Session(engine) as s:
        for _ in range(5):
            auth.record_failure(s, "patient10@example.com", now=old)
    assert _login(client, "patient10@example.com", GOOD).status_code == 200


def test_successful_login_resets_the_count(client):
    signup(client, {**ONBOARD, "email": "typo10@example.com"})
    for _ in range(4):
        _login(client, "typo10@example.com", "typo-typo")
    assert _login(client, "typo10@example.com", GOOD).status_code == 200
    for _ in range(4):
        assert _login(client, "typo10@example.com", "typo-typo").status_code == 401  # not locked yet


def test_email_is_matched_case_and_space_insensitively(client):
    signup(client, {**ONBOARD, "email": "mixed10@example.com"})
    for _ in range(5):
        _login(client, "  MIXED10@Example.com ", "nope-nope")
    assert _login(client, "mixed10@example.com", GOOD).status_code == 429


def test_one_locked_email_does_not_lock_others(client):
    signup(client, {**ONBOARD, "email": "locked10@example.com"})
    signup(client, {**ONBOARD, "email": "fine10@example.com"})
    for _ in range(5):
        _login(client, "locked10@example.com", "nope-nope")
    assert _login(client, "fine10@example.com", GOOD).status_code == 200


def test_raw_emails_are_never_stored(client):
    for _ in range(2):
        _login(client, "stranger@example.com", "whatever-123")
    rows = _attempts()
    assert rows and all("stranger" not in r.email_hash and len(r.email_hash) == 64 for r in rows)


def test_expired_attempts_are_cleaned_up(client):
    with Session(engine) as s:
        auth.record_failure(s, "old@example.com", now=time.time() - 3600)
    _login(client, "someone@example.com", "nope-nope")  # any new failure tidies the table
    assert [r.email_hash for r in _attempts()] == [auth._email_key("someone@example.com")]


def test_deleting_an_account_clears_its_attempts(client):
    _uid, h, _ = signup(client, {**ONBOARD, "email": "leaving10@example.com"})
    _login(client, "leaving10@example.com", "nope-nope")
    assert _attempts()
    client.request("DELETE", "/users/me", json={"password": GOOD}, headers=h)
    assert _attempts() == []
