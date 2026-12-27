import os
import secrets
from collections.abc import AsyncIterator
from urllib.parse import urlsplit

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def pytest_configure() -> None:
    os.environ.setdefault("JWT_SECRET_KEY", secrets.token_urlsafe(48))


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def auth_test_client(
    anyio_backend: str,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession]]]:
    assert anyio_backend == "asyncio"
    from app.core.database import get_session
    from app.main import app
    from app.models import Base

    database_url = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    if "TEST_DATABASE_URL" in os.environ:
        database = urlsplit(database_url).path.rsplit("/", maxsplit=1)[-1]
        is_postgres = database_url.startswith("postgresql+asyncpg://")
        is_isolated = database.casefold().endswith(("_test", "_testing"))
        if not is_postgres or not is_isolated:
            raise RuntimeError(
                "TEST_DATABASE_URL must use PostgreSQL and an isolated database "
                "ending in '_test' or '_testing'."
            )
    engine = create_async_engine(database_url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="https://testserver",
        ) as client:
            yield client, session_factory
    finally:
        app.dependency_overrides.pop(get_session, None)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await engine.dispose()
