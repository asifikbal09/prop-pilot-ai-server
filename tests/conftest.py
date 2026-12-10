"""Shared fixtures.

Tests run against a real Postgres (the docker compose `db` service) in a separate
`<DB_NAME>_test` database, migrated with Alembic and emptied after every test.
"""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable

import asyncpg
import pytest
from dotenv import dotenv_values

# Point the app at the local test database BEFORE any app module is imported.
# Setting DATABASE_URL="" in os.environ overrides any DATABASE_URL inside .env!
_env = {**dotenv_values(".env"), **os.environ}
TEST_DB = f"{_env.get('DB_NAME', 'proppilot')}_test"
os.environ["DB_NAME"] = TEST_DB
os.environ["DATABASE_URL"] = ""
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 40)

from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text, update  # noqa: E402

import app.db.all_models  # noqa: E402, F401
from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.users.models import Role, User  # noqa: E402

settings = get_settings()
assert settings.database_url.host in ("localhost", "127.0.0.1", "db") and (
    settings.database_url.database or ""
).endswith("_test"), (
    f"Refusing to run destructive tests against non-test DB: "
    f"{settings.database_url.host}/{settings.database_url.database}"
)
AUTH = "/api/v1/auth"
PASSWORD = "secret123"


async def _create_test_database() -> None:
    conn = await asyncpg.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD.get_secret_value(),
        database="postgres",
    )
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB
        )
        if not exists:
            await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await conn.close()


def pytest_sessionstart(session: pytest.Session) -> None:
    asyncio.run(_create_test_database())
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
        env=os.environ.copy(),
        capture_output=True,
    )


@pytest.fixture(autouse=True)
async def clean_db() -> AsyncIterator[None]:
    yield
    tables = ", ".join(Base.metadata.tables.keys())
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session", autouse=True)
async def dispose_engine() -> AsyncIterator[None]:
    yield
    await engine.dispose()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


@pytest.fixture
async def db_session():
    async with SessionLocal() as session:
        yield session


@pytest.fixture
def register(client: AsyncClient) -> Callable[..., Awaitable[dict]]:
    async def _register(
        email: str = "rahim@example.com",
        password: str = PASSWORD,
        full_name: str = "Rahim Uddin",
    ) -> dict:
        res = await client.post(
            f"{AUTH}/register",
            json={"email": email, "password": password, "full_name": full_name},
        )
        assert res.status_code == 201, res.text
        return res.json()

    return _register


@pytest.fixture
def login(client: AsyncClient) -> Callable[..., Awaitable[str]]:
    async def _login(email: str = "rahim@example.com", password: str = PASSWORD) -> str:
        res = await client.post(
            f"{AUTH}/login", data={"username": email, "password": password}
        )
        assert res.status_code == 200, res.text
        return res.json()["access_token"]

    return _login


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def user_token(register, login) -> str:
    await register(email="buyer@example.com", full_name="Buyer User")
    return await login(email="buyer@example.com")


@pytest.fixture
async def admin_token(register, login, db_session) -> str:
    await register(email="admin@example.com", full_name="Agency Admin")
    await db_session.execute(
        update(User).where(User.email == "admin@example.com").values(role=Role.ADMIN)
    )
    await db_session.commit()
    return await login(email="admin@example.com")
