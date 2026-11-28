from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db.dependencies import get_db
from app.core.customer_auth_dependencies import get_current_customer
from app.models.customer import Customer
from app.models.ticket import Ticket
from app.schemas.customer_dashboard import (
    CustomerDashboardStatistics,
    CustomerRecentTicket,
    CustomerDashboardResponse,
)

router = APIRouter(
    prefix="/customer-portal",
    tags=["Customer Portal"],
)


@router.get(
    "/dashboard",
    response_model=CustomerDashboardResponse,
)
def get_customer_dashboard(
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer),
):
    status_rows = db.execute(
        select(
            Ticket.status,
            func.count(Ticket.id),
        )
        .where(
            Ticket.customer_id == current_customer.id
        )
        .group_by(Ticket.status)
    ).all()

    status_counts = {
        status: count
        for status, count in status_rows
    }

    statistics = CustomerDashboardStatistics(
        total=sum(status_counts.values()),
        open=status_counts.get("open", 0),
        in_progress=status_counts.get("in_progress", 0),
        resolved=status_counts.get("resolved", 0),
        closed=status_counts.get("closed", 0),
    )

    recent_tickets = db.scalars(
        select(Ticket)
        .where(
            Ticket.customer_id == current_customer.id
        )
        .order_by(
            Ticket.created_at.desc(),
            Ticket.id.desc(),
        )
        .limit(5)
    ).all()

    return CustomerDashboardResponse(
        statistics=statistics,
        recent_tickets=[
            CustomerRecentTicket.model_validate(ticket)
            for ticket in recent_tickets
        ],
    )