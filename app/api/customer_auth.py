from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.security import (
    hash_password,
    verify_password,
)

from app.schemas.customer_auth import (
    CustomerProfileUpdateRequest,
    CustomerChangePasswordRequest,
    CustomerPasswordChangeResponse,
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

@router.patch(
    "/me",
    response_model=AuthenticatedCustomerResponse,
)
def update_customer_profile(
    payload: CustomerProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(
        get_current_customer
    ),
):
    try:
        customer = db.scalar(
            select(Customer)
            .where(Customer.id == current_customer.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if (
            customer is None
            or not customer.is_active
            or not customer.password_hash
        ):
            raise HTTPException(
                status_code=401,
                detail="Customer account unavailable",
            )

        normalized_email = str(
            payload.email
        ).strip().lower()

        email_changed = (
            normalized_email !=
            customer.email.strip().lower()
        )

        if email_changed:
            if not payload.current_password:
                raise HTTPException(
                    status_code=400,
                    detail="Current password is required to change email",
                )

            if not verify_password(
                payload.current_password,
                customer.password_hash,
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Current password is incorrect",
                )

            existing_customer = db.scalar(
                select(Customer.id)
                .where(
                    func.lower(Customer.email)
                    == normalized_email,
                    Customer.id != customer.id,
                )
                .limit(1)
            )

            if existing_customer is not None:
                raise HTTPException(
                    status_code=409,
                    detail="Email address is already registered",
                )

            customer.email = normalized_email

        customer.name = payload.name
        customer.phone = payload.phone

        db.flush()

        response = (
            AuthenticatedCustomerResponse.model_validate(
                customer
            )
        )

        db.commit()

        return response

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Unable to update profile because of conflicting account information",
        )

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to update customer profile",
        )

@router.patch(
    "/change-password",
    response_model=CustomerPasswordChangeResponse,
)
def change_customer_password(
    payload: CustomerChangePasswordRequest,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(
        get_current_customer
    ),
):
    try:
        customer = db.scalar(
            select(Customer)
            .where(Customer.id == current_customer.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if (
            customer is None
            or not customer.is_active
            or not customer.password_hash
        ):
            raise HTTPException(
                status_code=401,
                detail="Customer account unavailable",
            )

        if not verify_password(
            payload.current_password,
            customer.password_hash,
        ):
            raise HTTPException(
                status_code=400,
                detail="Current password is incorrect",
            )

        if verify_password(
            payload.new_password,
            customer.password_hash,
        ):
            raise HTTPException(
                status_code=400,
                detail="New password must be different from the current password",
            )

        customer.password_hash = hash_password(
            payload.new_password
        )

        db.commit()

        return CustomerPasswordChangeResponse(
            message="Password changed successfully"
        )

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to change customer password",
        )

    