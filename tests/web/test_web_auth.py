"""Test the signup checks that run before the app calls the API."""

import pytest

pytest.importorskip("streamlit")
import auth  # noqa: E402


@pytest.mark.parametrize(
    "email",
    [
        "ana@example.com",
        "ana@example.test",
        "ana.rivera@upr.edu",
        "ana+fleet@mail.example.co",
        "Ana@Example.test",
    ],
)
def test_valid_emails_are_accepted(email):
    assert auth.is_valid_email(email)


@pytest.mark.parametrize(
    "email",
    [
        "dfvdrnoeeno@.com",  # no domain name before the dot
        "ana@example",  # no dot and ending
        "ana@example.",  # dot with no ending
        "ana@example..com",  # empty part between dots
        "@example.com",  # nothing before the @
        "ana",  # no @ at all
        "ana@",  # nothing after the @
        "ana@@example.com",  # two @ signs
        "ana@exa mple.com",  # space in the domain
        "an a@example.com",  # space before the @
    ],
)
def test_invalid_emails_are_rejected(email):
    assert not auth.is_valid_email(email)


def test_signup_problem_reports_a_bad_email_first():
    assert auth.signup_problem("dfvdrnoeeno@.com", "pw", "pw") == auth.INVALID_EMAIL_MESSAGE


def test_signup_problem_accepts_good_input():
    assert auth.signup_problem("ana@example.com", "pw", "pw") is None


def test_signup_problem_still_checks_empty_fields_and_passwords():
    assert auth.signup_problem("", "", "") == "Enter your email and password."
    assert auth.signup_problem("ana@example.com", "one", "two") == "The passwords do not match."
