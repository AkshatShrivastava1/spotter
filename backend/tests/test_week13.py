"""Week 13: log out of all devices."""

from tests.conftest import ONBOARD, signup

PW = "correct-horse-battery"  # conftest.signup's default password


def _login(client, email):
    r = client.post("/auth/login", json={"email": email, "password": PW})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_every_device_is_signed_out(client):
    _uid, phone, _ = signup(client, {**ONBOARD, "email": "all13@example.com"})
    laptop = _login(client, "all13@example.com")
    assert client.post("/users/me/logout-all", headers=phone).status_code == 200
    assert client.get("/users/me", headers=phone).status_code == 401
    assert client.get("/users/me", headers=laptop).status_code == 401


def test_can_log_back_in_afterwards(client):
    _uid, h, _ = signup(client, {**ONBOARD, "email": "back13@example.com"})
    client.post("/users/me/logout-all", headers=h)
    fresh = _login(client, "back13@example.com")
    assert client.get("/users/me", headers=fresh).status_code == 200


def test_other_users_stay_signed_in(client):
    _a, h_a, _ = signup(client, {**ONBOARD, "email": "a13@example.com"})
    _b, h_b, _ = signup(client, {**ONBOARD, "email": "b13@example.com"})
    client.post("/users/me/logout-all", headers=h_a)
    assert client.get("/users/me", headers=h_b).status_code == 200


def test_needs_login(client):
    assert client.post("/users/me/logout-all").status_code == 401
