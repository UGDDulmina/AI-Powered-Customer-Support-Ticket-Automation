from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from sqlalchemy.orm import Session

from app.db.dependencies import get_db
from app.models.customer import Customer

from app.schemas.customer_auth import (
    CustomerRegisterRequest,
    CustomerLoginRequest,
    CustomerTokenResponse,
    AuthenticatedCustomerResponse
)

from app.services.customer_auth_service import (
    register_customer,
    authenticate_customer,
    CustomerEmailAlreadyExistsError
)

from app.core.customer_security import (
    create_customer_access_token
)

from app.core.customer_auth_dependencies import (
    get_current_customer
)


router = APIRouter(
    prefix="/customer-auth",
    tags=["Customer Authentication"]
)


@router.post(
    "/register",
    response_model=AuthenticatedCustomerResponse,
    status_code=status.HTTP_201_CREATED
)
def customer_register(
    payload: CustomerRegisterRequest,
    db: Session = Depends(get_db)
):
    try:
        customer = register_customer(
            db,
            payload
        )

        return customer

    except CustomerEmailAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Customer email already exists"
        )


@router.post(
    "/login",
    response_model=CustomerTokenResponse
)
def customer_login(
    payload: CustomerLoginRequest,
    db: Session = Depends(get_db)
):
    customer = authenticate_customer(
        db,
        str(payload.email),
        payload.password
    )

    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={
                "WWW-Authenticate": "Bearer"
            }
        )

    access_token = create_customer_access_token(
        customer.id
    )

    return CustomerTokenResponse(
        access_token=access_token,
        token_type="bearer"
    )


@router.get(
    "/me",
    response_model=AuthenticatedCustomerResponse
)
def get_customer_profile(
    current_customer: Customer = Depends(
        get_current_customer
    )
):
    return current_customer