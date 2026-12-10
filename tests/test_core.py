import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.exceptions.handlers import register_exception_handlers
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_settings_fail_fast_without_jwt_secret(monkeypatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_database_url_overrides_parts_and_uses_asyncpg() -> None:
    s = Settings(
        _env_file=None,
        JWT_SECRET="x" * 32,
        DATABASE_URL="postgresql://u:p@ep-neon.tech/d?sslmode=require&channel_binding=require",
    )
    assert s.database_url.drivername == "postgresql+asyncpg"
    assert (s.database_url.host, s.database_url.database) == ("ep-neon.tech", "d")
    assert "channel_binding" not in s.database_url.query
    assert "sslmode" not in s.database_url.query
    assert s.database_url.query["ssl"] == "require"


def test_password_is_hashed_with_argon2() -> None:
    hashed = hash_password("secret123")
    assert hashed.startswith("$argon2")
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)


def test_token_round_trip_and_tampering() -> None:
    token = create_access_token("user-1")
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "user-1"
    assert payload["exp"] > payload["iat"]
    assert decode_access_token(token[:-2] + "xx") is None
    assert decode_access_token("not-a-token") is None


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (BadRequestError("bad"), 400),
        (UnauthorizedError(), 401),
        (ForbiddenError(), 403),
        (NotFoundError("Property", "x"), 404),
        (ConflictError("User", "x"), 409),
    ],
)
def test_app_errors_map_to_status_codes(error, status) -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    def boom():
        raise error

    res = TestClient(app).get("/boom")
    assert res.status_code == status
    assert res.json() == {"detail": str(error)}


def test_unexpected_errors_do_not_leak_details() -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    def boom():
        raise RuntimeError("password=hunter2 in SELECT * FROM users")

    res = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert res.status_code == 500
    assert res.json() == {"detail": "Internal server error"}
