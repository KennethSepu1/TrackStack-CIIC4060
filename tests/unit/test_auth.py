"""Verify the authentication HTTP boundary without a database."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import jwt
import pytest
from fastapi.testclient import TestClient

from backend.dao.user import DuplicateEmailError, UserDAO
from backend.main import app

client = TestClient(app)
credentials = {"email": "student@example.test", "password": "test password"}
account = {"user_id": 42, "email": credentials["email"]}
secret = "test signing key not used in production"


@pytest.fixture(autouse=True)
def signing_key(monkeypatch):
    monkeypatch.setenv("TRACKSTACK_SESSION_SECRET", secret)


def test_signup_and_duplicate_do_not_expose_credentials(monkeypatch):
    create = Mock(side_effect=[account, DuplicateEmailError("private details")])
    monkeypatch.setattr(UserDAO, "create_user", create)
    signup = client.post("/api/v1/auth/signup", json=credentials)
    assert signup.status_code == 201
    assert signup.json() == account
    create.assert_called_once_with(**credentials)

    duplicate = client.post("/api/v1/auth/signup", json=credentials)
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "An account with that email already exists."}


def test_login_issues_expiring_token_accepted_by_session_route(monkeypatch):
    verify = Mock(return_value=account)
    monkeypatch.setattr(UserDAO, "authenticate_user", verify)
    login = client.post("/api/v1/auth/login", json=credentials)
    assert login.status_code == 200
    assert login.headers["Cache-Control"] == "no-store"
    session = login.json()
    assert session["user"] == account
    assert session["token_type"] == "bearer"
    expires = datetime.fromisoformat(session["expires_at"])
    assert timedelta(minutes=59) < expires - datetime.now(UTC) <= timedelta(hours=1)
    verify.assert_called_once_with(**credentials)

    token = session["access_token"]
    response = client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == account

    claims = jwt.decode(token, options={"verify_signature": False})
    assert not {"password", "password_hash"}.intersection(claims)
    claims["exp"] = datetime.now(UTC) - timedelta(seconds=1)
    expired = jwt.encode(claims, secret, algorithm="HS256")
    expired_response = client.get(
        "/api/v1/auth/session", headers={"Authorization": f"Bearer {expired}"}
    )
    assert expired_response.status_code == 401


def test_invalid_login_and_missing_session_return_401(monkeypatch):
    monkeypatch.setattr(UserDAO, "authenticate_user", Mock(return_value=None))
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 401
    assert client.get("/api/v1/auth/session").status_code == 401
    response = client.get(
        "/api/v1/auth/session", headers={"Authorization": "Bearer invalid-token"}
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_malformed_body_and_missing_secret_fail_before_dao(monkeypatch):
    verify = Mock()
    monkeypatch.setattr(UserDAO, "authenticate_user", verify)
    invalid = client.post("/api/v1/auth/login", json={"email": credentials["email"]})
    assert invalid.status_code == 400
    invalid_email = client.post("/api/v1/auth/login", json={"password": credentials["password"]})
    assert invalid_email.status_code == 400
    assert credentials["password"] not in invalid_email.text
    monkeypatch.delenv("TRACKSTACK_SESSION_SECRET")
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 503
    verify.assert_not_called()
