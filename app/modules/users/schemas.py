import uuid
from typing import Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.modules.users.models import Role

Password = Field(min_length=8, max_length=128)


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Password


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    role: Role


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Password

    @model_validator(mode="after")
    def new_differs_from_current(self) -> Self:
        if self.new_password == self.current_password:
            raise ValueError("New password must be different from the current one")
        return self


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Lifetime of the token in seconds")


class Message(BaseModel):
    detail: str
