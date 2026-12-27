import hashlib

import pytest
from fastapi import HTTPException, Request
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.routes.auth import CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import hash_refresh_token
from app.main import app
from app.models import RefreshToken, User


async def _csrf_header(client: AsyncClient) -> dict[str, str]:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 204
    csrf_token = client.cookies.get(CSRF_COOKIE_NAME)
    assert csrf_token is not None
    return {"X-CSRF-Token": csrf_token}


@pytest.mark.anyio
async def test_authentication_rotates_and_revokes_hashed_refresh_tokens(
    auth_test_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = auth_test_client
    credentials = {"email": "pilot@example.com", "password": "a-strong-password-123"}

    register_without_csrf = await client.post(
        "/api/v1/auth/register",
        json=credentials,
    )
    assert register_without_csrf.status_code == 403

    registered = await client.post(
        "/api/v1/auth/register",
        json=credentials,
        headers=await _csrf_header(client),
    )

    assert registered.status_code == 201
    response_body = registered.json()
    assert response_body["token_type"] == "bearer"
    assert response_body["expires_in"] == 15 * 60
    assert response_body["user"]["email"] == credentials["email"]
    access_token = response_body["access_token"]
    initial_refresh_token = client.cookies.get(REFRESH_COOKIE_NAME)
    initial_csrf_token = client.cookies.get(CSRF_COOKIE_NAME)
    assert initial_refresh_token is not None
    assert initial_csrf_token is not None

    refresh_cookie_header = next(
        value
        for value in registered.headers.get_list("set-cookie")
        if value.startswith(f"{REFRESH_COOKIE_NAME}=")
    )
    assert "HttpOnly" in refresh_cookie_header
    assert "Secure" in refresh_cookie_header
    assert "SameSite=strict" in refresh_cookie_header
    csrf_cookie_header = next(
        value
        for value in registered.headers.get_list("set-cookie")
        if value.startswith(f"{CSRF_COOKIE_NAME}=")
    )
    assert "HttpOnly" not in csrf_cookie_header
    assert "Secure" in csrf_cookie_header
    assert "SameSite=strict" in csrf_cookie_header
    assert registered.headers["cache-control"] == "no-store"

    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == credentials["email"])
        )
        assert user is not None
        assert user.password_hash is not None
        assert user.password_hash.startswith("$argon2id$")
        stored_refresh_hash = await session.scalar(
            select(RefreshToken.token_hash).where(
                RefreshToken.user_id == user.id,
            )
        )
        assert (
            stored_refresh_hash
            == hashlib.sha256(initial_refresh_token.encode("utf-8")).hexdigest()
        )
        assert initial_refresh_token not in stored_refresh_hash

    me_response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_response.status_code == 200

    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": credentials["email"], "password": "incorrect-password"},
        headers=await _csrf_header(client),
    )
    assert bad_login.status_code == 401

    login_without_csrf = await client.post("/api/v1/auth/login", json=credentials)
    assert login_without_csrf.status_code == 403

    login_response = await client.post(
        "/api/v1/auth/login",
        json=credentials,
        headers=await _csrf_header(client),
    )
    assert login_response.status_code == 200
    old_refresh_token = client.cookies.get(REFRESH_COOKIE_NAME)
    old_csrf_token = client.cookies.get(CSRF_COOKIE_NAME)
    assert old_refresh_token is not None
    assert old_csrf_token is not None

    csrf_rejected = await client.post("/api/v1/auth/refresh")
    assert csrf_rejected.status_code == 403
    mismatched_csrf = await client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": "not-the-cookie-token"},
    )
    assert mismatched_csrf.status_code == 403

    rotated = await client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": old_csrf_token},
    )
    assert rotated.status_code == 200
    new_refresh_token = client.cookies.get(REFRESH_COOKIE_NAME)
    new_csrf_token = client.cookies.get(CSRF_COOKIE_NAME)
    assert new_refresh_token is not None
    assert new_csrf_token is not None
    assert new_refresh_token != old_refresh_token
    assert new_csrf_token != old_csrf_token

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://testserver",
        cookies={
            REFRESH_COOKIE_NAME: old_refresh_token,
            CSRF_COOKIE_NAME: old_csrf_token,
        },
    ) as replay_client:
        replayed = await replay_client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": old_csrf_token},
        )
    assert replayed.status_code == 401

    logout = await client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": new_csrf_token},
    )
    assert logout.status_code == 204
    assert client.cookies.get(REFRESH_COOKIE_NAME) is None
    assert client.cookies.get(CSRF_COOKIE_NAME) is None

    async with session_factory() as session:
        revoked_at = await session.scalar(
            select(RefreshToken.revoked_at).where(
                RefreshToken.token_hash == hash_refresh_token(new_refresh_token)
            )
        )
        assert revoked_at is not None


@pytest.mark.anyio
async def test_rate_limiter_rejects_requests_after_the_configured_limit() -> None:
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "https",
            "path": "/api/v1/auth/login",
            "raw_path": b"/api/v1/auth/login",
            "query_string": b"",
            "headers": [],
            "client": ("198.51.100.24", 12345),
            "server": ("testserver", 443),
        }
    )
    limiter = InMemoryRateLimiter()

    await limiter.enforce(
        request,
        action="login",
        limit=1,
        window_seconds=60,
    )
    with pytest.raises(HTTPException) as error:
        await limiter.enforce(
            request,
            action="login",
            limit=1,
            window_seconds=60,
        )

    assert error.value.status_code == 429
    assert error.value.headers is not None
    assert "Retry-After" in error.value.headers
