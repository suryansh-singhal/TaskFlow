from app.services import email


def test_register_returns_tokens_and_creates_profile(client):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "New@Example.com", "full_name": "New User", "password": "Password123"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"] and body["refresh_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["email"] == "new@example.com"  # normalised to lowercase


def test_register_rejects_duplicate_email(client, alice):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": alice.email.upper(), "full_name": "Dup", "password": "Password123"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


def test_register_validation(client):
    bad_password = client.post(
        "/api/v1/auth/register", json={"email": "a@b.co", "full_name": "A", "password": "short"}
    )
    assert bad_password.status_code == 422
    assert bad_password.json()["error"]["code"] == "validation_error"
    assert any(d["field"] == "password" for d in bad_password.json()["error"]["details"])
    bad_email = client.post(
        "/api/v1/auth/register", json={"email": "nope", "full_name": "A", "password": "Password123"}
    )
    assert bad_email.status_code == 422


def test_password_is_not_stored_in_plaintext(alice):
    from sqlalchemy import select

    from app.db.session import get_sessionmaker
    from app.models import User

    db = get_sessionmaker()()
    stored = db.scalar(select(User.hashed_password).where(User.email == alice.email))
    db.close()
    assert stored.startswith("$argon2") and alice.password not in stored


def test_login_success_and_failure(client, alice):
    ok = client.post("/api/v1/auth/login", json={"email": alice.email, "password": alice.password})
    assert ok.status_code == 200
    wrong = client.post("/api/v1/auth/login", json={"email": alice.email, "password": "WrongPass1"})
    unknown = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "WrongPass1"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # no account enumeration


def test_protected_routes_require_valid_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(client, alice):
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {alice.tokens['refresh_token']}"})
    assert r.status_code == 401


def test_refresh_rotates_tokens(client, alice):
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": alice.tokens["refresh_token"]})
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != alice.tokens["refresh_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new['access_token']}"}).status_code == 200


def test_refresh_reuse_revokes_entire_family(client, alice):
    first = alice.tokens["refresh_token"]
    second = client.post("/api/v1/auth/refresh", json={"refresh_token": first}).json()
    # Replaying the already-rotated token is treated as theft...
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert replay.status_code == 401
    # ...so the legitimately issued successor is dead too.
    after = client.post("/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert after.status_code == 401


def test_logout_invalidates_access_and_refresh_tokens(client, alice):
    r = alice.post("/auth/logout", {"refresh_token": alice.tokens["refresh_token"]})
    assert r.status_code == 200
    assert alice.get("/auth/me").status_code == 401  # access token denylisted immediately
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": alice.tokens["refresh_token"]}).status_code == 401


def test_update_profile(alice):
    r = alice.patch("/auth/me", {"full_name": "Alice Cooper", "job_title": "CTO", "avatar_color": "#112233"})
    assert r.status_code == 200
    assert r.json()["full_name"] == "Alice Cooper" and r.json()["job_title"] == "CTO"
    assert alice.patch("/auth/me", {"avatar_color": "red"}).status_code == 422


def test_change_password_revokes_refresh_tokens(client, alice):
    assert alice.post("/auth/change-password", {"current_password": "nope", "new_password": "NewPass123"}).status_code == 422
    r = alice.post("/auth/change-password", {"current_password": alice.password, "new_password": "NewPass123"})
    assert r.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": alice.tokens["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": alice.email, "password": "NewPass123"}).status_code == 200


def _reset_token_from_outbox() -> str:
    body = email.OUTBOX[-1]["body"]
    return body.split("token=")[1].split()[0]


def test_forgot_and_reset_password_flow(client, alice):
    r = client.post("/api/v1/auth/forgot-password", json={"email": alice.email})
    assert r.status_code == 200
    assert email.OUTBOX[-1]["to"] == alice.email
    token = _reset_token_from_outbox()

    ok = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "Brandnew123"})
    assert ok.status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": alice.email, "password": "Brandnew123"}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": alice.email, "password": alice.password}).status_code == 401
    # single use
    again = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "Another123"})
    assert again.status_code == 422


def test_forgot_password_does_not_reveal_unknown_accounts(client):
    r = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r.status_code == 200
    assert len(email.OUTBOX) == 0


def test_reset_with_bad_token(client):
    r = client.post("/api/v1/auth/reset-password", json={"token": "x" * 40, "new_password": "Brandnew123"})
    assert r.status_code == 422


def test_login_is_rate_limited(client, alice, settings):
    settings.rate_limit_enabled = True
    settings.rate_limit_login = "3/60"
    codes = [
        client.post("/api/v1/auth/login", json={"email": alice.email, "password": "WrongPass1"}).status_code
        for _ in range(5)
    ]
    assert codes[:3] == [401, 401, 401]
    assert codes[3:] == [429, 429]


def test_error_responses_have_consistent_shape(client):
    r = client.get("/api/v1/auth/me")
    assert set(r.json()) == {"error"} and {"code", "message"} <= set(r.json()["error"])
    assert client.get("/api/v1/nope").json()["error"]["code"] == "http_error"
    assert "Traceback" not in r.text
