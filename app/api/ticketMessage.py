from fastapi import (
    APIRouter,
    Path,
    status,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.core.auth_dependencies import get_current_agent
from app.core.ticket_permissions import ensure_ticket_access

from app.models.support_agent import SupportAgent
from app.models.ticket import Ticket
from app.models.ticket_message import TicketMessage

from app.db.dependencies import get_db

from app.schemas.ticket_message import (
    TicketMessageResponse,
    TicketMessageCreate,
    MessageSenderType,
    Order,
)


router = APIRouter(
    prefix="/tickets",
    tags=["TicketMessage"],
)


@router.post(
    "/{ticket_id}/messages",
    response_model=TicketMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_message(
    message_data: TicketMessageCreate,
    ticket_id: int = Path(
        gt=0,
        le=2147483647,
    ),
    database_session: Session = Depends(get_db),
    current_agent: SupportAgent = Depends(
        get_current_agent
    ),
):
    ticket = database_session.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update()
    )

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found.",
        )

    ensure_ticket_access(
        ticket,
        current_agent,
    )

    if message_data.sender_type != MessageSenderType.AGENT:
        raise HTTPException(
            status_code=403,
            detail="Staff can only send agent messages.",
        )

    if ticket.status == "closed":
        raise HTTPException(
            status_code=409,
            detail="Cannot send messages to a closed ticket.",
        )

    content = message_data.content.strip()

    if not content:
        raise HTTPException(
            status_code=422,
            detail="Message cannot be empty.",
        )

    message = TicketMessage(
        ticket_id=ticket_id,
        sender_type="agent",
        content=content,
    )

    try:
        database_session.add(message)
        database_session.flush()
        database_session.refresh(message)

        response = TicketMessageResponse.model_validate(
            message
        )

        database_session.commit()

    except SQLAlchemyError as exc:
        database_session.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to send the message.",
        ) from exc

    return response


@router.get(
    "/{ticket_id}/messages",
    response_model=list[TicketMessageResponse],
)
def get_messages(
    ticket_id: int = Path(
        gt=0,
        le=2147483647,
    ),
    order: Order = Query(
        default=Order.ASC
    ),
    sender_type: MessageSenderType | None = Query(
        default=None
    ),
    database_session: Session = Depends(get_db),
    current_agent: SupportAgent = Depends(
        get_current_agent
    ),
):
    ticket = database_session.get(
        Ticket,
        ticket_id,
    )

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found.",
        )

    ensure_ticket_access(
        ticket,
        current_agent,
    )

    statement = select(TicketMessage).where(
        TicketMessage.ticket_id == ticket_id
    )

    if sender_type is not None:
        statement = statement.where(
            TicketMessage.sender_type ==
            sender_type.value
        )

    if order == Order.DESC:
        statement = statement.order_by(
            TicketMessage.created_at.desc(),
            TicketMessage.id.desc(),
        )
    else:
        statement = statement.order_by(
            TicketMessage.created_at.asc(),
            TicketMessage.id.asc(),
        )

    return database_session.scalars(
        statement
    ).all()