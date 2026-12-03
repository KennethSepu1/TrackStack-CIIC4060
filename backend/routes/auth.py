"""Authentication operations for the Streamlit application."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.handler.auth import Account, AuthHandler, Credentials, Session, unauthorized

router = APIRouter(prefix="/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


def require_session(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Account:
    """Require a bearer session before handling protected Phase III requests."""
    if credentials is None:
        raise unauthorized("Sign in to continue.")
    return AuthHandler().session(credentials.credentials)


@router.post("/signup", status_code=201, responses={400: {}, 409: {}})
def signup(credentials: Credentials) -> Account:
    """Register an account with an email and password."""
    return AuthHandler().signup(credentials)


@router.post("/login", responses={400: {}, 401: {}, 503: {}})
def login(credentials: Credentials, response: Response) -> Session:
    """Return a bearer token that is valid for one hour."""
    response.headers["Cache-Control"] = "no-store"
    return AuthHandler().login(credentials)


@router.get("/session", responses={401: {}, 503: {}})
def session(
    account: Annotated[Account, Depends(require_session)], response: Response
) -> Account:
    """Verify the bearer token and return the account associated with it."""
    response.headers["Cache-Control"] = "no-store"
    return account
