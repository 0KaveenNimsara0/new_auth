import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.config.settings import Settings
from app.infrastructure.database import Base
from app.infrastructure.runtime import loop_factory
from app.main import create_app


def pytest_asyncio_loop_factories():
    return {"selector": loop_factory}


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    # TEST_DATABASE_URL must identify an expendable test database.
    app = create_app(
        Settings(
            environment="test", database_url=os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite://")
        )
    )
    async with app.state.engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app),
            base_url="http://testserver",
            headers={"Origin": "http://localhost:5173"},
        ) as client:
            client.authforge_app = app
            yield client


async def csrf(client: AsyncClient) -> dict[str, str]:
    result = await client.get("/api/auth/csrf")
    assert result.status_code == 200
    return {"X-CSRF-Token": result.json()["token"]}


async def register_login(client: AsyncClient, email: str = "alex@example.com") -> dict:
    data = {"email": email, "password": "correct horse battery staple"}
    response = await client.post(
        "/api/auth/register", json={**data, "name": "Alex"}, headers=await csrf(client)
    )
    assert response.status_code == 202
    response = await client.post("/api/auth/login", json=data, headers=await csrf(client))
    assert response.status_code == 200
    return response.json()
