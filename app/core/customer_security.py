import os

from datetime import datetime, timedelta, timezone

import jwt


JWT_ALGORITHM = "HS256"

CUSTOMER_TOKEN_TYPE = "customer_access"


def get_customer_jwt_secret() -> str:
    secret = os.getenv("CUSTOMER_JWT_SECRET_KEY")

    if not secret or len(secret) < 32:
        raise RuntimeError(
            "CUSTOMER_JWT_SECRET_KEY must contain at least 32 characters"
        )

    return secret


def get_customer_token_expiration() -> int:
    minutes = int(
        os.getenv(
            "CUSTOMER_ACCESS_TOKEN_EXPIRE_MINUTES",
            "60"
        )
    )

    if minutes <= 0:
        raise RuntimeError(
            "Customer token expiration must be positive"
        )

    return minutes


def create_customer_access_token(
    customer_id: int
) -> str:
    now = datetime.now(timezone.utc)

    expiration = now + timedelta(
        minutes=get_customer_token_expiration()
    )

    payload = {
        "sub": str(customer_id),
        "type": CUSTOMER_TOKEN_TYPE,
        "role": "customer",
        "iat": now,
        "exp": expiration
    }

    return jwt.encode(
        payload,
        get_customer_jwt_secret(),
        algorithm=JWT_ALGORITHM
    )


def decode_customer_access_token(
    token: str
) -> int | None:
    secret = get_customer_jwt_secret()

    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            options={
                "require": [
                    "sub",
                    "type",
                    "role",
                    "iat",
                    "exp"
                ]
            }
        )

        if payload.get("type") != CUSTOMER_TOKEN_TYPE:
            return None

        if payload.get("role") != "customer":
            return None

        subject = payload.get("sub")

        if not isinstance(subject, str):
            return None

        customer_id = int(subject)

        if customer_id <= 0:
            return None

        return customer_id

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError
    ):
        return None