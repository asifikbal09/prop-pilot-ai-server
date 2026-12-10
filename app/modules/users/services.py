import uuid

from app.core.config import get_settings
from app.core.exceptions.errors import (
    BadRequestError,
    ConflictError,
    UnauthorizedError,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.modules.users.models import User
from app.modules.users.repositories import UserRepository
from app.modules.users.schemas import PasswordChange, Token, UserCreate, UserRead

INVALID_TOKEN = "Invalid or expired token"


class UserService:
    """Business rules for accounts."""

    def __init__(self, repo: UserRepository) -> None:
        self.repo = repo

    async def register(self, data: UserCreate) -> UserRead:
        email = data.email.lower()
        if await self.repo.get_by_email(email):
            raise ConflictError("User", email)
        user = User(
            email=email,
            full_name=data.full_name.strip(),
            password=hash_password(data.password),
        )
        return UserRead.model_validate(await self.repo.add(user))

    async def login(self, email: str, password: str) -> Token:
        user = await self.repo.get_by_email(email.lower())
        # One message for every failure: don't tell an attacker which part was wrong
        if user is None or not verify_password(password, user.password):
            raise UnauthorizedError("Incorrect email or password")
        if not user.is_active:
            raise UnauthorizedError("Account is disabled")
        return Token(
            access_token=create_access_token(str(user.id)),
            expires_in=get_settings().ACCESS_TOKEN_MINUTES * 60,
        )

    async def change_password(self, user: User, data: PasswordChange) -> None:
        if not verify_password(data.current_password, user.password):
            raise BadRequestError("Current password is incorrect")
        user.password = hash_password(data.new_password)
        await self.repo.save(user)

    async def get_user_by_token(self, token: str) -> User:
        payload = decode_access_token(token)
        if payload is None:
            raise UnauthorizedError(INVALID_TOKEN)
        try:
            user_id = uuid.UUID(payload["sub"])
        except ValueError as exc:
            raise UnauthorizedError(INVALID_TOKEN) from exc
        # Load the user fresh: role changes and disabled accounts apply at once
        user = await self.repo.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError(INVALID_TOKEN)
        return user
