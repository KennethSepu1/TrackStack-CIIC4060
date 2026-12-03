"""Register accounts and issue short-lived sessions for the Phase III client."""

import os
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from fastapi import HTTPException
from pydantic import BaseModel, Field, SecretStr

from backend.dao.user import DuplicateEmailError, UserDAO

_SESSION_TTL = timedelta(hours=1)
_ISSUER = "trackstack-api"
_AUDIENCE = "trackstack-web"


class Credentials(BaseModel):
    """Email and password accepted by signup and login."""

    email: str = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=1024)


class Account(BaseModel):
    """Public account fields returned after signup or session verification."""

    user_id: int
    email: str


class Session(BaseModel):
    """Bearer token and its expiration, with the signed-in account."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: Account


def _signing_key() -> bytes:
    key = os.environ.get("TRACKSTACK_SESSION_SECRET", "").encode("utf-8")
    if len(key) < 32:
        raise HTTPException(503, "Session service is unavailable.")
    return key


def unauthorized(detail: str) -> HTTPException:
    """Return a safe authentication error with the required bearer challenge."""
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


class AuthHandler:
    """Connect account persistence and credential verification to the API."""

    def signup(self, credentials: Credentials) -> Account:
        """Create an account and return its public fields."""
        try:
            user = UserDAO().create_user(
                email=credentials.email, password=credentials.password.get_secret_value()
            )
        except DuplicateEmailError:
            raise HTTPException(409, "An account with that email already exists.") from None
        except ValueError:
            raise HTTPException(400, "Enter a valid email and password.") from None
        return Account.model_validate(user)

    def login(self, credentials: Credentials) -> Session:
        """Verify credentials and issue a signed session with a one-hour lifetime."""
        key = _signing_key()
        user = UserDAO().authenticate_user(
            email=credentials.email, password=credentials.password.get_secret_value()
        )
        if user is None:
            raise unauthorized("Invalid email or password.")
        account = Account.model_validate(user)
        issued_at = datetime.now(UTC).replace(microsecond=0)
        expires_at = issued_at + _SESSION_TTL
        access_token = jwt.encode(
            {
                "sub": str(account.user_id),
                "email": account.email,
                "iss": _ISSUER,
                "aud": _AUDIENCE,
                "iat": issued_at,
                "exp": expires_at,
            },
            key,
            algorithm="HS256",
        )
        return Session(access_token=access_token, expires_at=expires_at, user=account)

    def session(self, token: str) -> Account:
        """Return the public account from a valid, unexpired bearer token."""
        try:
            claims = jwt.decode(
                token,
                _signing_key(),
                algorithms=["HS256"],
                audience=_AUDIENCE,
                issuer=_ISSUER,
                options={"require": ["sub", "email", "iat", "exp"]},
            )
            return Account(user_id=int(claims["sub"]), email=claims["email"])
        except (jwt.InvalidTokenError, ValueError):
            raise unauthorized("Invalid or expired session.") from None
