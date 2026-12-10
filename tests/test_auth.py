import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.exceptions.errors import ForbiddenError
from app.core.security import create_access_token, decode_access_token
from app.modules.users.dependencies import require_admin
from app.modules.users.models import Role, User
from tests.conftest import AUTH, PASSWORD, bearer

# ---------- register ----------


async def test_register_creates_user_with_default_role(client: AsyncClient) -> None:
    res = await client.post(
        f"{AUTH}/register",
        json={"email": "Rahim@Example.com", "full_name": "Rahim Uddin", "password": PASSWORD},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "rahim@example.com"
    assert body["role"] == "user"
    assert body["is_active"] is True
    assert "password" not in body
    uuid.UUID(body["id"])


async def test_register_stores_hashed_password(register, db_session) -> None:
    await register()
    user = await db_session.scalar(select(User).where(User.email == "rahim@example.com"))
    assert user.password != PASSWORD
    assert user.password.startswith("$argon2")


async def test_register_duplicate_email_is_409_case_insensitive(register, client) -> None:
    await register()
    res = await client.post(
        f"{AUTH}/register",
        json={"email": "RAHIM@example.com", "full_name": "Other", "password": PASSWORD},
    )
    assert res.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "full_name": "Rahim", "password": PASSWORD},
        {"email": "a@example.com", "full_name": "Rahim", "password": "short"},
        {"email": "a@example.com", "full_name": "R", "password": PASSWORD},
        {"email": "a@example.com", "password": PASSWORD},
    ],
)
async def test_register_validation_is_422(client: AsyncClient, payload) -> None:
    res = await client.post(f"{AUTH}/register", json=payload)
    assert res.status_code == 422


# ---------- login ----------


async def test_login_returns_jwt_for_the_user(register, client) -> None:
    user = await register()
    res = await client.post(
        f"{AUTH}/login", data={"username": "RAHIM@example.com", "password": PASSWORD}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == get_settings().ACCESS_TOKEN_MINUTES * 60
    payload = decode_access_token(body["access_token"])
    assert payload is not None
    assert payload["sub"] == user["id"]
    assert "exp" in payload


async def test_login_same_error_for_wrong_password_and_unknown_email(register, client) -> None:
    await register()
    wrong_pw = await client.post(
        f"{AUTH}/login", data={"username": "rahim@example.com", "password": "wrongpass"}
    )
    no_user = await client.post(
        f"{AUTH}/login", data={"username": "ghost@example.com", "password": PASSWORD}
    )
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json() == {"detail": "Incorrect email or password"}


async def test_login_disabled_account_is_401(register, client, db_session) -> None:
    await register()
    await db_session.execute(update(User).values(is_active=False))
    await db_session.commit()
    res = await client.post(
        f"{AUTH}/login", data={"username": "rahim@example.com", "password": PASSWORD}
    )
    assert res.status_code == 401


# ---------- me / token checks ----------


async def test_me_returns_current_user(register, login, client) -> None:
    user = await register()
    res = await client.get(f"{AUTH}/me", headers=bearer(await login()))
    assert res.status_code == 200
    assert res.json() == user


async def test_me_without_token_is_401(client: AsyncClient) -> None:
    res = await client.get(f"{AUTH}/me")
    assert res.status_code == 401


async def test_me_with_garbage_token_is_401(client: AsyncClient) -> None:
    res = await client.get(f"{AUTH}/me", headers=bearer("garbage"))
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"


async def test_me_with_expired_token_is_401(register, client) -> None:
    user = await register()
    s = get_settings()
    past = datetime.now(UTC) - timedelta(minutes=5)
    token = jwt.encode(
        {"sub": user["id"], "iat": past, "exp": past},
        s.JWT_SECRET.get_secret_value(),
        algorithm=s.JWT_ALGORITHM,
    )
    res = await client.get(f"{AUTH}/me", headers=bearer(token))
    assert res.status_code == 401


async def test_me_with_token_for_unknown_user_is_401(client: AsyncClient) -> None:
    for sub in (str(uuid.uuid4()), "not-a-uuid"):
        res = await client.get(f"{AUTH}/me", headers=bearer(create_access_token(sub)))
        assert res.status_code == 401


async def test_disabling_user_revokes_existing_token(register, login, client, db_session) -> None:
    await register()
    token = await login()
    await db_session.execute(update(User).values(is_active=False))
    await db_session.commit()
    res = await client.get(f"{AUTH}/me", headers=bearer(token))
    assert res.status_code == 401


async def test_role_is_read_from_database(register, login, client, db_session) -> None:
    await register()
    token = await login()
    await db_session.execute(update(User).values(role=Role.ADMIN))
    await db_session.commit()
    res = await client.get(f"{AUTH}/me", headers=bearer(token))
    assert res.json()["role"] == "admin"


async def test_require_admin_allows_admin_and_blocks_user() -> None:
    admin = User(email="a@x.com", full_name="Admin", password="x", role=Role.ADMIN)
    user = User(email="u@x.com", full_name="User", password="x", role=Role.USER)
    assert await require_admin(admin) is admin
    with pytest.raises(ForbiddenError):
        await require_admin(user)


# ---------- password change ----------


async def test_password_change_success(register, login, client) -> None:
    await register()
    res = await client.post(
        f"{AUTH}/password-change",
        headers=bearer(await login()),
        json={"current_password": PASSWORD, "new_password": "newsecret456"},
    )
    assert res.status_code == 200
    assert res.json() == {"detail": "Password changed successfully"}

    old = await client.post(
        f"{AUTH}/login", data={"username": "rahim@example.com", "password": PASSWORD}
    )
    assert old.status_code == 401
    assert await login(password="newsecret456")


async def test_password_change_wrong_current_is_400(register, login, client) -> None:
    await register()
    res = await client.post(
        f"{AUTH}/password-change",
        headers=bearer(await login()),
        json={"current_password": "wrongpass", "new_password": "newsecret456"},
    )
    assert res.status_code == 400
    assert await login()  # old password still works


@pytest.mark.parametrize(
    "payload",
    [
        {"current_password": PASSWORD, "new_password": PASSWORD},
        {"current_password": PASSWORD, "new_password": "short"},
        {"current_password": PASSWORD},
    ],
)
async def test_password_change_validation_is_422(register, login, client, payload) -> None:
    await register()
    res = await client.post(
        f"{AUTH}/password-change", headers=bearer(await login()), json=payload
    )
    assert res.status_code == 422


async def test_password_change_requires_auth(client: AsyncClient) -> None:
    res = await client.post(
        f"{AUTH}/password-change",
        json={"current_password": PASSWORD, "new_password": "newsecret456"},
    )
    assert res.status_code == 401
