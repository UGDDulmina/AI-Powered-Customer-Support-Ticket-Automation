from datetime import datetime

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_validator,
)


class CustomerTicketCreate(BaseModel):
    subject: str = Field(
        min_length=3,
        max_length=200,
    )

    description: str = Field(
        min_length=10,
        max_length=5000,
    )

    model_config = ConfigDict(extra="forbid")

    @field_validator(
        "subject",
        "description",
        mode="before",
    )
    @classmethod
    def strip_text(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value


class CustomerTicketResponse(BaseModel):
    id: int
    subject: str
    description: str
    status: str
    priority: str
    category: str | None = None
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


class CustomerTicketPaginatedResponse(BaseModel):
    items: list[CustomerTicketResponse]
    total: int
    page: int
    limit: int
    total_pages: int
    has_next: bool
    has_previous: bool