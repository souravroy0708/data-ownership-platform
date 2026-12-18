from __future__ import annotations

import uuid
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints, model_validator

from app.domain.catalog import Purpose
from app.schemas.common import ORMModel

# Whitespace is trimmed before length checks, so "     " is rejected as empty.
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Organisation = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    display_name: DisplayName
    organisation: Organisation | None = None
    as_owner: bool = True
    as_requester: bool = False

    @model_validator(mode="after")
    def _at_least_one_role(self) -> RegisterIn:
        if not (self.as_owner or self.as_requester):
            raise ValueError("Choose at least one role: owner or requester")
        return self


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)  # not validated: never reveal why a login failed
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    display_name: str
    organisation: str | None
    is_owner: bool
    is_requester: bool
    is_admin: bool
    owner_code: str
    requester_code: str


class UserUpdate(BaseModel):
    display_name: DisplayName | None = None
    organisation: Organisation | None = None
    is_owner: bool | None = None
    is_requester: bool | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class LimitsIn(BaseModel):
    min_price: float = Field(ge=0, le=1_000_000)
    target_price: float | None = Field(default=None, ge=0, le=1_000_000)
    allowed_purposes: list[Purpose] = Field(min_length=1)
    max_days: int = Field(ge=1, le=365)
    currency: str = Field(default="GBP", pattern="^[A-Z]{3}$")

    @model_validator(mode="after")
    def _target_above_min(self) -> LimitsIn:
        if self.target_price is not None and self.target_price < self.min_price:
            raise ValueError("Opening price cannot be below the minimum price")
        return self


class LimitsOut(BaseModel):
    min_price: float
    target_price: float | None
    allowed_purposes: list[str]
    max_days: int
    currency: str
