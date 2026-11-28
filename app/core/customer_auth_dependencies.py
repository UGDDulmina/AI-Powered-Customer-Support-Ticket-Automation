from fastapi import (
    Depends,
    HTTPException,
    status
)

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from sqlalchemy.orm import Session

from app.db.dependencies import get_db
from app.models.customer import Customer

from app.core.customer_security import (
    decode_customer_access_token
)


customer_bearer_scheme = HTTPBearer(
    scheme_name="CustomerBearer",
    auto_error=False
)


def get_current_customer(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        customer_bearer_scheme
    ),
    db: Session = Depends(get_db)
) -> Customer:
    unauthorized_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired customer access token",
        headers={
            "WWW-Authenticate": "Bearer"
        }
    )

    if credentials is None:
        raise unauthorized_exception

    customer_id = decode_customer_access_token(
        credentials.credentials
    )

    if customer_id is None:
        raise unauthorized_exception

    customer = db.get(
        Customer,
        customer_id
    )

    if customer is None:
        raise unauthorized_exception

    if not customer.is_active:
        raise unauthorized_exception

    if not customer.password_hash:
        raise unauthorized_exception

    return customer