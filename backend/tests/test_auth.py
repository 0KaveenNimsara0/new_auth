from datetime import timedelta

import pytest
from conftest import csrf, register_login
from httpx import AsyncClient
from sqlalchemy import select, update

from app.infrastructure.database import EmailRow, SessionRow, TokenRow, UserRow, now


async def test_complete_flow_rotation_logout_and_replay(client: AsyncClient) -> None:
    assert (await client.get("/api/auth/me")).status_code == 401
    headers = await csrf(client)
    anonymous = client.cookies.get("authforge")
    await register_login(client)
    authenticated = client.cookies.get("authforge")
    assert anonymous != authenticated
    assert (await client.get("/api/protected")).status_code == 200
    assert (await client.get("/api/admin/users")).status_code == 403
    cookie = (await client.get("/api/auth/csrf")).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert (await client.post("/api/auth/logout", headers=headers)).status_code == 403
    assert (await client.post("/api/auth/logout", headers=await csrf(client))).status_code == 200
    client.cookies.set("authforge", authenticated)
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_csrf_origin_and_safe_errors(client: AsyncClient) -> None:
    data = {"email": "nobody@example.com", "password": "anything"}
    assert (await client.post("/api/auth/login", json=data)).status_code == 403
    headers = await csrf(client)
    assert (
        await client.post(
            "/api/auth/login", json=data, headers={**headers, "Origin": "https://evil.example"}
        )
    ).status_code == 403
    result = await client.post("/api/auth/login", json=data, headers=headers)
    assert result.status_code == 401
    assert result.json()["detail"] == "Invalid email or password"


async def test_registration_duplicate_and_validation(client: AsyncClient) -> None:
    payload = {
        "email": "alex@example.com",
        "name": "Alex",
        "password": "correct horse battery staple",
    }
    first = await client.post("/api/auth/register", json=payload, headers=await csrf(client))
    second = await client.post("/api/auth/register", json=payload, headers=await csrf(client))
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    assert (
        await client.post(
            "/api/auth/register", json={**payload, "role": "admin"}, headers=await csrf(client)
        )
    ).status_code == 422
    assert (
        await client.post(
            "/api/auth/register", json={**payload, "password": "short"}, headers=await csrf(client)
        )
    ).status_code == 422


async def token_from_outbox(client: AsyncClient, purpose: str) -> str:
    async with client.authforge_app.state.factory() as db:
        row = await db.scalar(select(EmailRow).where(EmailRow.subject == f"AuthForge: {purpose}"))
        assert row
        return row.body.split("#token=")[1]


async def test_verification_reset_one_time_and_revocation(client: AsyncClient) -> None:
    await register_login(client)
    verify = await token_from_outbox(client, "verify")
    assert (
        await client.post("/api/auth/verify", json={"token": verify}, headers=await csrf(client))
    ).status_code == 200
    assert (await client.get("/api/auth/me")).json()["verified"] is True
    assert (
        await client.post("/api/auth/verify", json={"token": verify}, headers=await csrf(client))
    ).status_code == 401
    response = await client.post(
        "/api/auth/request-reset", json={"email": "alex@example.com"}, headers=await csrf(client)
    )
    unknown = await client.post(
        "/api/auth/request-reset", json={"email": "unknown@example.com"}, headers=await csrf(client)
    )
    assert response.json() == unknown.json()
    token = await token_from_outbox(client, "reset")
    payload = {"token": token, "password": "a different secure passphrase"}
    assert (
        await client.post("/api/auth/reset", json=payload, headers=await csrf(client))
    ).status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (
        await client.post("/api/auth/reset", json=payload, headers=await csrf(client))
    ).status_code == 401
    assert (
        await client.post(
            "/api/auth/login",
            json={"email": "alex@example.com", "password": payload["password"]},
            headers=await csrf(client),
        )
    ).status_code == 200


async def test_expiration(client: AsyncClient) -> None:
    await register_login(client)
    token = await token_from_outbox(client, "verify")
    async with client.authforge_app.state.factory.begin() as db:
        await db.execute(update(TokenRow).values(expires=now() - timedelta(seconds=1)))
    assert (
        await client.post("/api/auth/verify", json={"token": token}, headers=await csrf(client))
    ).status_code == 401
    async with client.authforge_app.state.factory.begin() as db:
        await db.execute(update(SessionRow).values(expires=now() - timedelta(seconds=1)))
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_profile_password_and_permissions(client: AsyncClient) -> None:
    user = await register_login(client)
    token = await token_from_outbox(client, "verify")
    assert (
        await client.post("/api/auth/verify", json={"token": token}, headers=await csrf(client))
    ).status_code == 200
    response = await client.patch(
        "/api/auth/profile", json={"name": "Alex M"}, headers=await csrf(client)
    )
    assert response.json()["name"] == "Alex M"
    async with client.authforge_app.state.factory.begin() as db:
        await db.execute(update(UserRow).where(UserRow.id == user["id"]).values(role="admin"))
    assert (await client.get("/api/admin/users")).status_code == 200
    assert (
        await client.put(
            f"/api/admin/users/{user['id']}/role",
            json={"role": "member"},
            headers=await csrf(client),
        )
    ).status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_unverified_admin_requires_verification_for_sensitive_actions(
    client: AsyncClient,
) -> None:
    user = await register_login(client)
    async with client.authforge_app.state.factory.begin() as db:
        await db.execute(update(UserRow).where(UserRow.id == user["id"]).values(role="admin"))
    for path in ("/api/admin/users", "/api/admin/roles"):
        response = await client.get(path)
        assert response.status_code == 403
        assert "Verify your email" in response.json()["detail"]
    assert (
        await client.put(
            f"/api/admin/users/{user['id']}/role",
            json={"role": "member"},
            headers=await csrf(client),
        )
    ).status_code == 403
    # Basic access and recovery stay available, including in the same session.
    assert (await client.get("/api/auth/me")).status_code == 200
    assert (await client.get("/api/protected")).status_code == 200
    token = await token_from_outbox(client, "verify")
    assert (
        await client.post("/api/auth/verify", json={"token": token}, headers=await csrf(client))
    ).status_code == 200
    assert (await client.get("/api/admin/users")).status_code == 200
    assert (await client.get("/api/admin/roles")).status_code == 200


def test_smtp_credentials_require_tls_and_complete_pair() -> None:
    from pydantic import ValidationError

    from app.config.settings import Settings

    for config in (
        {
            "smtp_username": "sender@gmail.com",
            "smtp_password": "test-only",
            "smtp_start_tls": False,
        },
        {"smtp_username": "sender@gmail.com", "smtp_password": "", "smtp_start_tls": True},
        {"smtp_username": "", "smtp_password": "test-only", "smtp_start_tls": True},
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **config)
    settings = Settings(
        _env_file=None,
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="sender@gmail.com",
        smtp_password="test-only",
        smtp_start_tls=True,
    )
    assert settings.smtp_start_tls


async def test_password_change_revokes_session(client: AsyncClient) -> None:
    await register_login(client)
    response = await client.post(
        "/api/auth/change-password",
        json={
            "current_password": "correct horse battery staple",
            "new_password": "new correct horse battery staple",
        },
        headers=await csrf(client),
    )
    assert response.status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_rate_limit(client: AsyncClient) -> None:
    headers = await csrf(client)
    for _ in range(10):
        response = await client.post(
            "/api/auth/login",
            json={"email": "missing@example.com", "password": "wrong"},
            headers=headers,
        )
        assert response.status_code == 401
    assert (
        await client.post(
            "/api/auth/login",
            json={"email": "missing@example.com", "password": "wrong"},
            headers=headers,
        )
    ).status_code == 429


async def test_revoked_session_cannot_be_resurrected(client: AsyncClient) -> None:
    store = client.authforge_app.state.store
    await store.write("test-id", b'{"uid":"test"}', 300, 300)
    await store.remove("test-id")
    await store.write("test-id", b'{"uid":"test"}', 300, 300)
    assert await store.read("test-id", 300) == b"{}"


@pytest.mark.parametrize(
    "role,permission,expected",
    [
        ("member", "users:manage", False),
        ("unknown", "profile:read", False),
        ("admin", "users:manage", True),
    ],
)
def test_policy(role: str, permission: str, expected: bool) -> None:
    from app.config.settings import Settings
    from app.domain.models import User, permits

    assert (
        permits(User("id", "a@example.com", "hash", "A", role), permission, Settings().roles)
        is expected
    )


def test_production_configuration() -> None:
    from pydantic import ValidationError

    from app.config.settings import Settings

    with pytest.raises(ValidationError):
        Settings(environment="production")
