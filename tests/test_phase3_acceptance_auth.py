"""Phase III account and session acceptance checks (#42).

Signup and login use the real UserDAO against the local Docker database.
Accounts created here use acceptance-*@example.test emails and are deleted
after each test. The token checks need no database.
"""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict

from backend.dao.user import UserDAO
from backend.main import app

SECRET = "local acceptance test signing key only"
TEST_EMAILS = "acceptance-%@example.test"
PROTECTED_PATHS = [
    "auth/session",
    "maps/latest-pings",
    "maps/parking-areas",
    "maps/road-segments",
    "tracking/daily-ping-counts",
    "tracking/vehicles/1/breadcrumb?from_ts=2025-11-28T00:00:00Z&to_ts=2025-11-29T00:00:00Z",
]
INVALID_SIGNUPS = {
    "email without @": {"email": "acceptance-no-at-sign", "password": "valid password"},
    "email with a space": {"email": "acceptance two@example.test", "password": "valid password"},
    "non-ASCII email": {"email": "acceptance-josé@example.test", "password": "valid password"},
    "email over 254 characters": {"email": "acceptance-" + "a" * 250 + "@example.test", "password": "valid password"},
    "empty password": {"email": "acceptance-empty-password@example.test", "password": ""},
    "missing password": {"email": "acceptance-missing-password@example.test"},
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TRACKSTACK_SESSION_SECRET", SECRET)
    with TestClient(app, base_url="http://localhost/api/v1/") as test_client:
        yield test_client


@pytest.fixture
def docker_url(monkeypatch):
    """Point the API at Docker and delete the test accounts afterwards."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run Docker integration tests")
    options = conninfo_to_dict(url)
    if options.get("host") not in {"127.0.0.1", "localhost", "::1"} or options.get("dbname") != "ciic4060_test":
        pytest.fail("Tests require a loopback host and database ciic4060_test")
    monkeypatch.setenv("DATABASE_URL", url)
    yield url
    with psycopg.connect(url, connect_timeout=5) as connection:
        connection.execute("DELETE FROM projectfall2026.user_account WHERE email LIKE %s", (TEST_EMAILS,))


def new_email():
    return f"acceptance-{uuid4().hex}@example.test"


def stored_accounts(url, email=None):
    with psycopg.connect(url, connect_timeout=5) as connection:
        if email is None:
            return connection.execute("SELECT count(*) FROM projectfall2026.user_account").fetchone()[0]
        return connection.execute(
            "SELECT count(*) FROM projectfall2026.user_account WHERE email = %s", (email,)
        ).fetchone()[0]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def re_sign(token, secret=SECRET, **claim_changes):
    """Copy a real token's claims, change some, and sign it again."""
    claims = jwt.decode(token, options={"verify_signature": False})
    return jwt.encode({**claims, **claim_changes}, secret, algorithm="HS256")


# Signup


def test_duplicate_signup_ignores_case_and_spaces_and_keeps_the_first_password(client, docker_url):
    email = new_email()

    first = client.post("auth/signup", json={"email": email, "password": "first password"})
    again = client.post("auth/signup", json={"email": f"  {email.upper()} ", "password": "second password"})

    assert first.status_code == 201
    assert again.status_code == 409
    assert stored_accounts(docker_url, email) == 1
    assert client.post("auth/login", json={"email": email, "password": "second password"}).status_code == 401
    assert client.post("auth/login", json={"email": email, "password": "first password"}).status_code == 200


@pytest.mark.parametrize("body", INVALID_SIGNUPS.values(), ids=INVALID_SIGNUPS.keys())
def test_invalid_signup_returns_400_and_stores_nothing(client, docker_url, body):
    before = stored_accounts(docker_url)

    response = client.post("auth/signup", json=body)

    assert response.status_code == 400
    assert stored_accounts(docker_url) == before


# Login


def test_unknown_email_and_wrong_password_get_the_same_401(client, docker_url):
    email = new_email()
    client.post("auth/signup", json={"email": email, "password": "right password"})

    wrong_password = client.post("auth/login", json={"email": email, "password": "wrong password"})
    unknown_email = client.post("auth/login", json={"email": new_email(), "password": "right password"})

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert "access_token" not in response.json()
    # The same message for both, so the login form does not reveal which emails exist.
    assert wrong_password.json() == unknown_email.json()


# Sessions


@pytest.fixture
def valid_token(client, monkeypatch):
    """A real signed token for a stubbed account, so these checks need no database."""
    account = {"user_id": 7, "email": "acceptance-token@example.test"}
    monkeypatch.setattr(UserDAO, "authenticate_user", lambda *_args, **_kwargs: account)
    return client.post("auth/login", json={"email": account["email"], "password": "unused"}).json()["access_token"]


@pytest.mark.parametrize("path", PROTECTED_PATHS)
@pytest.mark.parametrize("token_kind", ["none", "garbage", "expired", "wrong secret"])
def test_protected_endpoints_reject_a_missing_or_bad_token(client, valid_token, path, token_kind):
    tokens = {
        "none": None,
        "garbage": "not-a-token",
        "expired": re_sign(valid_token, exp=datetime.now(UTC) - timedelta(seconds=1)),
        "wrong secret": re_sign(valid_token, secret="a different signing key of the same length"),
    }
    token = tokens[token_kind]

    response = client.get(path, headers=bearer(token) if token else {})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_real_account_session_opens_data_until_it_expires_or_is_dropped(client, docker_url):
    email = new_email()
    client.post("auth/signup", json={"email": email, "password": "session password"})
    token = client.post("auth/login", json={"email": email, "password": "session password"}).json()["access_token"]
    expired = re_sign(token, exp=datetime.now(UTC) - timedelta(seconds=1))

    assert client.get("auth/session", headers=bearer(token)).json()["email"] == email
    assert client.get("maps/parking-areas", params={"limit": 1}, headers=bearer(token)).status_code == 200
    assert client.get("maps/parking-areas", params={"limit": 1}, headers=bearer(expired)).status_code == 401
    # Logout happens in Streamlit, which drops the token. A request without it is refused.
    assert client.get("maps/parking-areas", params={"limit": 1}).status_code == 401
