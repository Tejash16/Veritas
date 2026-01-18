"""Phase 3 auth tests: refresh rotation, lockout, admin management, forced change."""

import pytest


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _login(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def _create_user(client, admin_token, username, password="initial-pass-123", role="auditor"):
    response = client.post(
        "/api/admin/users",
        headers=_auth(admin_token),
        json={"username": username, "password": password, "role": role},
    )
    assert response.status_code == 201, response.text
    return response.json()


# ---- Login response shape ---------------------------------------------------

def test_login_returns_pair_and_flag(client):
    response = _login(client, "demo", "demo123")
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["must_change_password"] is False
    assert body["user"]["username"] == "demo"
    assert body["user"]["role"] == "auditor"


# ---- Refresh rotation -------------------------------------------------------

def test_refresh_rotation(client):
    old_refresh = _login(client, "demo", "demo123").json()["refresh_token"]

    response = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert response.status_code == 200
    pair = response.json()
    assert pair["refresh_token"] != old_refresh

    # New access token works
    assert client.get("/api/auth/validate", headers=_auth(pair["access_token"])).status_code == 200
    # New refresh token works (and rotates again)
    assert client.post("/api/auth/refresh", json={"refresh_token": pair["refresh_token"]}).status_code == 200


def test_replayed_refresh_rejected(client):
    refresh = _login(client, "demo", "demo123").json()["refresh_token"]
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 200
    # Same token again — already revoked by rotation
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 401


def test_garbage_refresh_rejected(client):
    assert client.post("/api/auth/refresh", json={"refresh_token": "nonsense"}).status_code == 401


# ---- Logout -----------------------------------------------------------------

def test_logout_revokes_refresh(client):
    refresh = _login(client, "demo", "demo123").json()["refresh_token"]
    assert client.post("/api/auth/logout", json={"refresh_token": refresh}).status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 401
    # Idempotent — logging out again still 200
    assert client.post("/api/auth/logout", json={"refresh_token": refresh}).status_code == 200


# ---- Lockout ----------------------------------------------------------------

def test_lockout_after_10_failures(client):
    username = "lockout-target"
    for _ in range(10):
        assert _login(client, username, "wrong").status_code == 401
    # 11th attempt is blocked before any password check
    assert _login(client, username, "wrong").status_code == 429

    # Clean up: every TestClient request shares ip "testclient" — leftover rows
    # would creep toward the 30-failures/IP threshold and poison later tests.
    from app.db.models import LoginAttempt
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        db.query(LoginAttempt).filter(LoginAttempt.username == username).delete()
        db.commit()
    finally:
        db.close()


# ---- Admin endpoints --------------------------------------------------------

def test_admin_endpoints_reject_non_admin(client, demo_token):
    assert client.get("/api/admin/users", headers=_auth(demo_token)).status_code == 403
    assert client.post(
        "/api/admin/users",
        headers=_auth(demo_token),
        json={"username": "x-nope", "password": "password-123", "role": "auditor"},
    ).status_code == 403


def test_admin_list_users(client, admin_token):
    response = client.get("/api/admin/users", headers=_auth(admin_token))
    assert response.status_code == 200
    usernames = [u["username"] for u in response.json()]
    assert "admin" in usernames and "demo" in usernames


def test_admin_create_user_and_duplicate(client, admin_token):
    body = _create_user(client, admin_token, "created-user")
    assert body["role"] == "auditor"
    assert body["must_change_password"] is True

    response = client.post(
        "/api/admin/users",
        headers=_auth(admin_token),
        json={"username": "created-user", "password": "another-pass-123", "role": "auditor"},
    )
    assert response.status_code == 409


def test_created_user_login_forces_change(client, admin_token):
    _create_user(client, admin_token, "forced-user", password="temp-pass-123")
    response = _login(client, "forced-user", "temp-pass-123")
    assert response.status_code == 200
    assert response.json()["must_change_password"] is True


def test_admin_deactivate_user(client, admin_token):
    user = _create_user(client, admin_token, "deactivate-me", password="temp-pass-123")
    login = _login(client, "deactivate-me", "temp-pass-123").json()

    response = client.patch(
        f"/api/admin/users/{user['user_id']}",
        headers=_auth(admin_token),
        json={"is_active": False},
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    # Existing access token dies (per-request is_active check)
    assert client.get("/api/auth/validate", headers=_auth(login["access_token"])).status_code == 401
    # Refresh token was revoked
    assert client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]}).status_code == 401
    # Fresh login blocked
    assert _login(client, "deactivate-me", "temp-pass-123").status_code == 401


def test_admin_cannot_deactivate_self(client, admin_token):
    me = next(
        u for u in client.get("/api/admin/users", headers=_auth(admin_token)).json()
        if u["username"] == "admin"
    )
    response = client.patch(
        f"/api/admin/users/{me['user_id']}",
        headers=_auth(admin_token),
        json={"is_active": False},
    )
    assert response.status_code == 400


def test_admin_reset_password(client, admin_token):
    user = _create_user(client, admin_token, "reset-me", password="original-pass-1")
    response = client.post(
        f"/api/admin/users/{user['user_id']}/reset-password", headers=_auth(admin_token)
    )
    assert response.status_code == 200
    temp = response.json()["temp_password"]

    assert _login(client, "reset-me", "original-pass-1").status_code == 401
    login = _login(client, "reset-me", temp)
    assert login.status_code == 200
    assert login.json()["must_change_password"] is True


def test_admin_unknown_and_malformed_user_id(client, admin_token):
    assert client.patch(
        "/api/admin/users/00000000-0000-0000-0000-000000000000",
        headers=_auth(admin_token), json={"is_active": True},
    ).status_code == 404
    assert client.patch(
        "/api/admin/users/not-a-uuid",
        headers=_auth(admin_token), json={"is_active": True},
    ).status_code == 404


# ---- Change password --------------------------------------------------------

def test_change_password_flow(client, admin_token):
    _create_user(client, admin_token, "changer", password="first-pass-123")
    login = _login(client, "changer", "first-pass-123").json()
    assert login["must_change_password"] is True

    response = client.post(
        "/api/auth/change-password",
        headers=_auth(login["access_token"]),
        json={"current_password": "first-pass-123", "new_password": "second-pass-456"},
    )
    assert response.status_code == 200
    pair = response.json()
    assert pair["must_change_password"] is False

    # Old refresh token revoked; returned pair works
    assert client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]}).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": pair["refresh_token"]}).status_code == 200
    validate = client.get("/api/auth/validate", headers=_auth(pair["access_token"]))
    assert validate.status_code == 200
    assert validate.json()["must_change_password"] is False

    # Old password no longer works, new one does
    assert _login(client, "changer", "first-pass-123").status_code == 401
    assert _login(client, "changer", "second-pass-456").status_code == 200


def test_change_password_wrong_current(client, admin_token):
    _create_user(client, admin_token, "wrong-current", password="first-pass-123")
    token = _login(client, "wrong-current", "first-pass-123").json()["access_token"]
    response = client.post(
        "/api/auth/change-password",
        headers=_auth(token),
        json={"current_password": "not-the-password", "new_password": "second-pass-456"},
    )
    assert response.status_code == 401


# ---- Password validation ----------------------------------------------------

@pytest.mark.parametrize("password", ["x" * 73, "é" * 40])  # 73 ascii bytes / 80 utf-8 bytes
def test_new_password_over_72_bytes_rejected(client, admin_token, password):
    response = client.post(
        "/api/admin/users",
        headers=_auth(admin_token),
        json={"username": "never-created", "password": password, "role": "auditor"},
    )
    assert response.status_code == 422


def test_short_new_password_rejected(client, admin_token):
    _create_user(client, admin_token, "short-pass", password="first-pass-123")
    token = _login(client, "short-pass", "first-pass-123").json()["access_token"]
    response = client.post(
        "/api/auth/change-password",
        headers=_auth(token),
        json={"current_password": "first-pass-123", "new_password": "short"},
    )
    assert response.status_code == 422
