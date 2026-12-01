from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator
)


class CustomerRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=2,
        max_length=100
    )

    email: EmailStr = Field(
        max_length=255
    )

    phone: str | None = Field(
        default=None,
        max_length=20
    )

    password: str = Field(
        min_length=12,
        max_length=128
    )

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value):
        if isinstance(value, str):
            return value.strip() or None

        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError(
                "Password cannot contain only whitespace"
            )

        return value


class CustomerLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(
        max_length=255
    )

    password: str = Field(
        min_length=1,
        max_length=128
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()

        return value


class CustomerTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AuthenticatedCustomerResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: int
    name: str
    email: EmailStr
    phone: str | None
    is_active: bool
    created_at: datetime
    role: Literal["customer"] = "customer"

class CustomerProfileUpdateRequest(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr = Field(
        max_length=255,
    )

    phone: str | None = Field(
        default=None,
        max_length=20,
    )

    current_password: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
    )

    model_config = ConfigDict(extra="forbid")

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value):
        if isinstance(value, str):
            return value.strip() or None

        return value


class CustomerChangePasswordRequest(BaseModel):
    current_password: str = Field(
        min_length=1,
        max_length=128,
    )

    new_password: str = Field(
        min_length=12,
        max_length=128,
    )

    model_config = ConfigDict(extra="forbid")

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value):
        if not value.strip():
            raise ValueError(
                "Password cannot contain only whitespace"
            )

        return value


class CustomerPasswordChangeResponse(BaseModel):
    message: str