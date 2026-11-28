from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CustomerDashboardStatistics(BaseModel):
    total: int
    open: int
    in_progress: int
    resolved: int
    closed: int


class CustomerRecentTicket(BaseModel):
    id: int
    subject: str
    status: str
    priority: str
    category: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CustomerDashboardResponse(BaseModel):
    statistics: CustomerDashboardStatistics
    recent_tickets: list[CustomerRecentTicket]