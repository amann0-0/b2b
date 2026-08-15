"""Integration tests: authentication."""
from datetime import UTC

from tests.helpers import register_user


async def test_register_and_login_flow(client):
    reg = await register_user(client, "flow@example.com")
    token = reg["token"]
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "flow@example.com"

    login = await client.post(
        "/api/v1/auth/login", json={"email": "flow@example.com", "password": "password123"}
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


async def test_login_wrong_password(client):
    await register_user(client, "wrong@example.com")
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "wrong@example.com", "password": "wrongpass"}
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


async def test_duplicate_email_registration(client):
    await register_user(client, "dup@example.com")
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "DUP@example.com",
            "password": "password123",
            "full_name": "Dup",
            "organization_name": "Dup Org",
        },
    )
    assert resp.status_code == 409


async def test_unauthenticated_access_denied(client):
    resp = await client.get("/api/v1/projects")
    assert resp.status_code == 401


async def test_password_reset_flow(client):
    await register_user(client, "reset@example.com")
    resp = await client.post(
        "/api/v1/auth/request-password-reset", json={"email": "reset@example.com"}
    )
    assert resp.status_code == 200

    # The API stores only a hash of the reset token (never the raw token).
    # To complete the flow in tests, inject a raw token directly into the DB.
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from app.core.security import generate_token, hash_token
    from app.database import SessionLocal
    from app.models.user import User

    raw_token = generate_token()
    async with SessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.email == "reset@example.com"))
        ).scalar_one()
        user.password_reset_token = hash_token(raw_token)
        user.password_reset_expires = datetime.now(UTC) + timedelta(hours=1)
        await db.commit()

    resp = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "password": "newpassword456"},
    )
    assert resp.status_code == 200

    login = await client.post(
        "/api/v1/auth/login", json={"email": "reset@example.com", "password": "newpassword456"}
    )
    assert login.status_code == 200


async def test_email_verification(client):
    await register_user(client, "verify@example.com")
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models.user import User

    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == "verify@example.com"))).scalar_one()
        token = user.email_verification_token

    resp = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 200


async def test_logout_revokes_session(client):
    reg = await register_user(client, "logout@example.com")
    token = reg["token"]

    # login again -> create a session
    login = await client.post(
        "/api/v1/auth/login", json={"email": "logout@example.com", "password": "password123"}
    )
    token2 = login.json()["access_token"]

    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models.user import Session as SessionModel

    async with SessionLocal() as db:
        sessions = (await db.execute(select(SessionModel))).scalars().all()
        assert len(sessions) >= 1

    resp = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 204

    # The session behind token2 should now be revoked (401)
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token2}"})
    assert me.status_code == 401
