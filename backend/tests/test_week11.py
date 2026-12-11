"""Week 11: a failed login takes the same work whether or not the email has an account."""

import hashlib

import pytest
from sqlalchemy import delete
from sqlmodel import Session

from app import auth
from app.db import engine
from app.models import LoginAttempt, User
from tests.conftest import ONBOARD, signup

GOOD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def _no_lockouts():
    with Session(engine) as s:
        s.exec(delete(LoginAttempt))
        s.commit()


@pytest.fixture()
def scrypt_calls(monkeypatch):
    """Count how many times the slow password hash runs."""
    calls = []
    real = hashlib.scrypt

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(auth.hashlib, "scrypt", counting)
    return calls


def _login(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_unknown_email_still_runs_the_password_hash(client, scrypt_calls):
    r = _login(client, "nobody-here11@example.com", "whatever-123")
    assert r.status_code == 401 and len(scrypt_calls) == 1


def test_wrong_password_runs_it_exactly_once_too(client, scrypt_calls):
    signup(client, {**ONBOARD, "email": "real11@example.com"})
    scrypt_calls.clear()
    r = _login(client, "real11@example.com", "wrong-password")
    assert r.status_code == 401 and len(scrypt_calls) == 1


def test_account_without_a_password_is_treated_like_an_unknown_email(client, scrypt_calls):
    with Session(engine) as s:  # rows from before logins existed have no password hash
        s.add(User(name="Old", email="legacy11@example.com", password_hash=None))
        s.commit()
    r = _login(client, "legacy11@example.com", "")
    assert r.status_code == 401 and len(scrypt_calls) == 1


def test_both_failures_look_identical(client):
    signup(client, {**ONBOARD, "email": "same11@example.com"})
    unknown = _login(client, "nope11@example.com", "wrong-password")
    wrong = _login(client, "same11@example.com", "wrong-password")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


def test_the_dummy_hash_never_logs_anyone_in():
    assert auth.DUMMY_HASH.startswith("scrypt$")
    assert not auth.check_login("", None) and not auth.check_login("anything", None)


def test_real_logins_still_work(client):
    signup(client, {**ONBOARD, "email": "works11@example.com"})
    assert _login(client, "works11@example.com", GOOD).status_code == 200
