"""Persist user accounts and verify credentials for the authentication handler."""

import hashlib
import hmac
import re
import secrets

from psycopg.rows import dict_row

from backend.db import get_connection


_EMAIL_PATTERN = re.compile(r"[^@\s\x00-\x1f\x7f]+@[^@\s\x00-\x1f\x7f]+")
_HASH_VERSION = "pbkdf2_sha256_v1"
_HASH_ITERATIONS = 600_000
_SALT_SIZE = 16
_DIGEST_SIZE = 32
_DUMMY_HASH = f"{_HASH_VERSION}${'00' * _SALT_SIZE}${'00' * _DIGEST_SIZE}"


class DuplicateEmailError(ValueError):
    """An account with the normalized email already exists."""


def _normalize_email(email: str) -> str:
    if not isinstance(email, str):
        raise ValueError("Email must be a valid address.")
    email = email.strip().lower()
    if len(email) > 254 or not email.isascii() or not _EMAIL_PATTERN.fullmatch(email):
        raise ValueError("Email must be a valid address.")
    return email


def _encode_password(password: str) -> bytes:
    if not isinstance(password, str) or not 1 <= len(password) <= 1024:
        raise ValueError("Password must be between 1 and 1024 characters.")
    try:
        return password.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Password must contain valid Unicode characters.") from None


def _derive_digest(password: bytes, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password, salt, _HASH_ITERATIONS, _DIGEST_SIZE)


def _hash_password(password: bytes) -> str:
    salt = secrets.token_bytes(_SALT_SIZE)
    digest = _derive_digest(password, salt)
    return f"{_HASH_VERSION}${salt.hex()}${digest.hex()}"


def _verify_password(password: bytes, encoded_hash: str) -> bool:
    try:
        version, salt_hex, digest_hex = encoded_hash.split("$")
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    if version != _HASH_VERSION or len(salt) != _SALT_SIZE or len(expected) != _DIGEST_SIZE:
        return False
    return hmac.compare_digest(_derive_digest(password, salt), expected)


class UserDAO:
    def create_user(self, *, email: str, password: str) -> dict[str, int | str]:
        """Register an account and return its ID and normalized email."""
        email = _normalize_email(email)
        password_hash = _hash_password(_encode_password(password))

        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                INSERT INTO projectfall2026.user_account (email, password_hash)
                VALUES (%s, %s)
                ON CONFLICT ON CONSTRAINT user_account_email_unique DO NOTHING
                RETURNING user_id, email
                """,
                (email, password_hash),
            )
            user = cursor.fetchone()
            if user is None:
                raise DuplicateEmailError("An account with that email already exists.")
            return user

    def authenticate_user(self, *, email: str, password: str) -> dict[str, int | str] | None:
        """Return safe account fields for valid credentials, or None."""
        try:
            email = _normalize_email(email)
            password_bytes = _encode_password(password)
        except ValueError:
            return None

        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT user_id, email, password_hash
                FROM projectfall2026.user_account
                WHERE email = %s
                """,
                (email,),
            )
            user = cursor.fetchone()

        # Perform comparable hashing work for unknown accounts and incorrect passwords.
        stored_hash = _DUMMY_HASH if user is None else user["password_hash"]
        if not _verify_password(password_bytes, stored_hash) or user is None:
            return None
        return {"user_id": user["user_id"], "email": user["email"]}
