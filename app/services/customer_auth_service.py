from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.customer import Customer

from app.schemas.customer_auth import (
    CustomerRegisterRequest
)

from app.core.security import (
    hash_password,
    verify_password
)


class CustomerEmailAlreadyExistsError(Exception):
    pass


def get_customer_by_email(
    db: Session,
    email: str
) -> Customer | None:
    normalized_email = email.strip().lower()

    statement = select(Customer).where(
        func.lower(Customer.email) == normalized_email
    )

    return db.execute(
        statement
    ).scalars().first()


def register_customer(
    db: Session,
    payload: CustomerRegisterRequest
) -> Customer:
    normalized_email = str(
        payload.email
    ).strip().lower()

    existing_customer = get_customer_by_email(
        db,
        normalized_email
    )

    if existing_customer is not None:
        raise CustomerEmailAlreadyExistsError()

    customer = Customer(
        name=payload.name,
        email=normalized_email,
        phone=payload.phone,
        password_hash=hash_password(
            payload.password
        ),
        is_active=True
    )

    db.add(customer)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise CustomerEmailAlreadyExistsError()

    db.refresh(customer)

    return customer


def authenticate_customer(
    db: Session,
    email: str,
    password: str
) -> Customer | None:
    customer = get_customer_by_email(
        db,
        email
    )

    if customer is None:
        return None

    if not customer.is_active:
        return None

    if not customer.password_hash:
        return None

    if not verify_password(
        password,
        customer.password_hash
    ):
        return None

    return customer