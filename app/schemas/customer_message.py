from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_validator,
)


class CustomerMessageCreate(BaseModel):
    content: str = Field(
        min_length=1,
        max_length=5000,
    )

    model_config = ConfigDict(
        extra="forbid"
    )

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value


class CustomerMessageResponse(BaseModel):
    id: int
    ticket_id: int
    sender_type: Literal[
        "customer",
        "agent",
    ]
    content: str
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )