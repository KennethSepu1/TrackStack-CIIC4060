"""Account integration checks for the disposable Docker database."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict

from backend.dao.user import DuplicateEmailError, UserDAO
from backend.main import app


@pytest.fixture
def accounts(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run Docker integration tests")
    options = conninfo_to_dict(url)
    if options.get("host") not in {"127.0.0.1", "localhost", "::1"} or options.get("dbname") != "ciic4060_test":
        pytest.fail("Tests require a loopback host and database ciic4060_test")
    monkeypatch.setenv("DATABASE_URL", url)
    emails = [f"dao-{uuid4().hex}@example.test" for _ in range(2)]

    try:
        yield url, emails
    finally:
        with psycopg.connect(url, connect_timeout=5) as connection:
            connection.execute(
                "DELETE FROM projectfall2026.user_account WHERE email = ANY(%s)",
                (emails,),
            )


def test_registration_stores_distinct_hashes_and_returns_safe_fields(accounts):
    url, (email, other_email) = accounts
    dao = UserDAO()
    password = "  Prueba con espacios y acentó  "

    user = dao.create_user(email=f" {email.upper()} ", password=password)
    dao.create_user(email=other_email, password=password)
    assert user == {"user_id": user["user_id"], "email": email}
    assert isinstance(user["user_id"], int) and user["user_id"] > 0

    with psycopg.connect(url, connect_timeout=5) as connection:
        hashes = connection.execute(
            "SELECT password_hash FROM projectfall2026.user_account WHERE email = ANY(%s)",
            ([email, other_email],),
        ).fetchall()
    assert len(set(hashes)) == 2
    assert all(stored.startswith("pbkdf2_sha256_v1$") and password not in stored for stored, in hashes)

    assert dao.authenticate_user(email=email.upper(), password=password) == user
    assert dao.authenticate_user(email=email, password=password.strip()) is None
    assert dao.authenticate_user(email="invalid", password=password) is None
    assert dao.authenticate_user(email=f"{uuid4().hex}@example.test", password=password) is None


def test_concurrent_signup_with_the_same_normalized_email_keeps_one_account(accounts):
    _, (email, _) = accounts
    dao = UserDAO()
    start = Barrier(2, timeout=10)
    passwords = ("successful race credential one", "successful race credential two")

    def register(credentials):
        variant, password = credentials
        start.wait()
        try:
            return dao.create_user(email=variant, password=password)
        except DuplicateEmailError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(register, zip((email, f" {email.upper()} "), passwords, strict=True)))

    assert sum(result is not None for result in results) == 1
    for password, result in zip(passwords, results, strict=True):
        assert dao.authenticate_user(email=email, password=password) == result


def test_api_registers_and_authenticates_persisted_account(accounts, monkeypatch):
    _, (email, _) = accounts
    monkeypatch.setenv("TRACKSTACK_SESSION_SECRET", "local test session signing secret only")
    credentials = {"email": email, "password": "test password persisted via API"}
    with TestClient(app, base_url="http://localhost/api/v1/") as client:
        registered = client.post("auth/signup", json=credentials)
        assert registered.status_code == 201
        assert registered.json() == {"user_id": registered.json()["user_id"], "email": email}
        assert client.post("auth/signup", json=credentials).status_code == 409
        assert client.post("auth/login", json={**credentials, "password": "wrong"}).status_code == 401
        session = client.post("auth/login", json=credentials)
        assert session.status_code == 200
        result = client.get(
            "auth/session", headers={"Authorization": f"Bearer {session.json()['access_token']}"}
        )
    assert result.json() == registered.json()
