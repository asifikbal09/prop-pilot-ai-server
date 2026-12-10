from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from app.core.exceptions.errors import ForbiddenError
from app.db.session import SessionDep
from app.modules.users.models import Role, User
from app.modules.users.repositories import UserRepository
from app.modules.users.services import UserService


def get_user_service(session: SessionDep) -> UserService:
    return UserService(UserRepository(session))


UserServiceDep = Annotated[UserService, Depends(get_user_service)]

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
optional_oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login", auto_error=False
)


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], service: UserServiceDep
) -> User:
    return await service.get_user_by_token(token)


async def get_optional_user(
    token: Annotated[str | None, Depends(optional_oauth2_scheme)],
    service: UserServiceDep,
) -> User | None:
    if not token:
        return None
    return await service.get_user_by_token(token)


CurrentUserDep = Annotated[User, Depends(get_current_user)]
OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]


async def require_admin(user: CurrentUserDep) -> User:
    if user.role != Role.ADMIN:
        raise ForbiddenError("Admins only")
    return user


AdminDep = Annotated[User, Depends(require_admin)]
