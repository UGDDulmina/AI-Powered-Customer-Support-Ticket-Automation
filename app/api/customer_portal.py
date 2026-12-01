from fastapi import (
    APIRouter,
    Depends,
    BackgroundTasks,
    HTTPException,
    status,
)
from typing import Literal
from math import ceil

from app.models.ticket_message import TicketMessage

from app.schemas.customer_message import (
    CustomerMessageCreate,
    CustomerMessageResponse,
)

from fastapi import Query, Path

from app.schemas.customer_ticket import (
    CustomerTicketPaginatedResponse,
)

from sqlalchemy import select, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.db.dependencies import get_db
from app.core.customer_auth_dependencies import get_current_customer

from app.models.customer import Customer
from app.models.ticket import Ticket
from app.models.ticket_activity import TicketActivity
from app.models.ai_automation_job import AIAutomationJob

from app.schemas.customer_dashboard import (
    CustomerDashboardStatistics,
    CustomerRecentTicket,
    CustomerDashboardResponse,
)

from app.schemas.customer_ticket import (
    CustomerTicketCreate,
    CustomerTicketResponse,
)

from app.schemas.ticket import TicketStatus
from app.schemas.ticket_activity import TicketActivityAction

from app.services.ticket_categorizer import categorize_ticket
from app.services.ticket_priprity_predictor import predict_ticket_priority
from app.services.agent_assignment_service import find_least_busy_agent
from app.services.ticket_automation_service import process_ai_automation_job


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
        ticket_status: count
        for ticket_status, count in status_rows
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


@router.post(
    "/tickets",
    response_model=CustomerTicketResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_customer_ticket(
    ticket_data: CustomerTicketCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer),
):
    predicted_category = categorize_ticket(
        subject=ticket_data.subject,
        description=ticket_data.description,
    )

    predicted_priority = predict_ticket_priority(
        subject=ticket_data.subject,
        description=ticket_data.description,
    )

    try:
        selected_agent = find_least_busy_agent(db)

        assigned_agent_id = (
            selected_agent.id
            if selected_agent is not None
            else None
        )

        ticket = Ticket(
            customer_id=current_customer.id,
            subject=ticket_data.subject,
            description=ticket_data.description,
            category=predicted_category,
            priority=predicted_priority,
            status=TicketStatus.OPEN.value,
            assigned_agent_id=assigned_agent_id,
        )

        db.add(ticket)
        db.flush()

        automation_job = AIAutomationJob(
            ticket_id=ticket.id,
            status="pending",
            attempt_count=0,
            started_at=None,
            completed_at=None,
        )

        db.add(automation_job)

        creation_activity = TicketActivity(
            ticket_id=ticket.id,
            action=TicketActivityAction.CREATED.value,
            old_value=None,
            new_value=ticket.status,
            performed_by=f"customer:{current_customer.id}",
        )

        db.add(creation_activity)

        if assigned_agent_id is not None:
            assignment_activity = TicketActivity(
                ticket_id=ticket.id,
                action=TicketActivityAction.ASSIGNED.value,
                old_value=None,
                new_value=str(assigned_agent_id),
                performed_by="system",
            )

            db.add(assignment_activity)

        db.flush()
        db.refresh(ticket)

        job_id = automation_job.id

        response = CustomerTicketResponse.model_validate(
            ticket
        )

        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to create the support ticket.",
        ) from exc

    background_tasks.add_task(
        process_ai_automation_job,
        job_id,
    )

    return response

@router.get(
    "/tickets",
    response_model=CustomerTicketPaginatedResponse,
)
def get_customer_tickets(
    page: int = Query(
        default=1,
        ge=1,
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=100,
    ),
    search: str | None = Query(
        default=None,
        max_length=200,
    ),
    ticket_status: Literal[
        "open",
        "in_progress",
        "resolved",
        "closed",
    ] | None = Query(
        default=None,
        alias="status",
    ),
    priority: Literal[
        "low",
        "medium",
        "high",
        "urgent",
    ] | None = Query(default=None),
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(
        get_current_customer
    ),
):
    statement = select(Ticket).where(
        Ticket.customer_id == current_customer.id
    )

    if search and search.strip():
        statement = statement.where(
            Ticket.subject.icontains(
                search.strip(),
                autoescape=True,
            )
        )

    if ticket_status is not None:
        statement = statement.where(
            Ticket.status == ticket_status
        )

    if priority is not None:
        statement = statement.where(
            Ticket.priority == priority
        )

    total = db.scalar(
        select(func.count())
        .select_from(statement.subquery())
    ) or 0

    total_pages = ceil(total / limit)

    tickets = db.scalars(
        statement
        .order_by(
            Ticket.created_at.desc(),
            Ticket.id.desc(),
        )
        .offset((page - 1) * limit)
        .limit(limit)
    ).all()

    return CustomerTicketPaginatedResponse(
        items=[
            CustomerTicketResponse.model_validate(
                ticket
            )
            for ticket in tickets
        ],
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_previous=page > 1,
    )

def get_owned_customer_ticket(
    ticket_id: int,
    customer_id: int,
    db: Session,
    lock: bool = False,
) -> Ticket:
    statement = select(Ticket).where(
        Ticket.id == ticket_id,
        Ticket.customer_id == customer_id,
    )

    if lock:
        statement = statement.with_for_update()

    ticket = db.scalar(statement)

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Support ticket not found.",
        )

    return ticket

@router.get(
    "/tickets/{ticket_id}",
    response_model=CustomerTicketResponse,
)
def get_customer_ticket(
    ticket_id: int = Path(
        gt=0,
        le=2147483647,
    ),
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(
        get_current_customer
    ),
):
    ticket = get_owned_customer_ticket(
        ticket_id=ticket_id,
        customer_id=current_customer.id,
        db=db,
    )

    return CustomerTicketResponse.model_validate(
        ticket
    )

@router.get(
    "/tickets/{ticket_id}/messages",
    response_model=list[CustomerMessageResponse],
)
def get_customer_ticket_messages(
    ticket_id: int = Path(
        gt=0,
        le=2147483647,
    ),
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(
        get_current_customer
    ),
):
    ticket = get_owned_customer_ticket(
        ticket_id=ticket_id,
        customer_id=current_customer.id,
        db=db,
    )

    messages = db.scalars(
        select(TicketMessage)
        .where(
            TicketMessage.ticket_id == ticket.id,
            TicketMessage.sender_type.in_(
                ["customer", "agent"]
            ),
        )
        .order_by(
            TicketMessage.created_at.asc(),
            TicketMessage.id.asc(),
        )
    ).all()

    return messages

@router.post(
    "/tickets/{ticket_id}/messages",
    response_model=CustomerMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_customer_ticket_message(
    message_data: CustomerMessageCreate,
    ticket_id: int = Path(
        gt=0,
        le=2147483647,
    ),
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(
        get_current_customer
    ),
):
    ticket = get_owned_customer_ticket(
        ticket_id=ticket_id,
        customer_id=current_customer.id,
        db=db,
        lock=True,
    )

    if ticket.status == "closed":
        raise HTTPException(
            status_code=409,
            detail="Cannot send messages to a closed ticket.",
        )

    message = TicketMessage(
        ticket_id=ticket.id,
        sender_type="customer",
        content=message_data.content,
    )

    try:
        db.add(message)
        db.flush()
        db.refresh(message)

        response = CustomerMessageResponse.model_validate(
            message
        )

        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to send the message.",
        ) from exc

    return response