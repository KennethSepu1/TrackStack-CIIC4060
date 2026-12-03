"""Run the real app with AppTest and a fake API: nothing protected renders before a valid login."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("pydeck")
requests = pytest.importorskip("requests")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP_FILE = str(Path(__file__).resolve().parents[2] / "web_application" / "app.py")
TOKEN = "token-for-ana"
ACCOUNT = {"user_id": 1, "email": "ana@example.test"}
LOGIN_RESULT = {
    "access_token": TOKEN,
    "token_type": "bearer",
    "expires_at": "2026-12-03T21:00:00Z",
    "user": ACCOUNT,
}
EMPTY_PAGE = {"items": [], "limit": 1000, "offset": 0, "count": 0}
EXPIRED = {"detail": "Invalid or expired session."}


def start_app():
    """Return an AppTest for app.py that has not run yet."""
    return AppTest.from_file(APP_FILE, default_timeout=15)


def start_app_with_token():
    """Return an AppTest whose session already holds a token, as after a login."""
    app = start_app()
    app.session_state["access_token"] = TOKEN
    return app


def titles(app):
    """Return the page titles that were rendered."""
    return [title.value for title in app.title]


def submit_login(app, email, password):
    """Fill in and submit the login form."""
    app.text_input[0].set_value(email)
    app.text_input[1].set_value(password)
    app.button[0].click().run()


# Logged out


def test_logged_out_visitor_only_sees_login(fake_api):
    app = start_app().run()
    assert not app.exception
    assert titles(app) == ["Login"]
    assert len(app.text_input) == 2
    assert not app.sidebar.button
    assert not app.dataframe
    # No session check and no data request without a token.
    assert fake_api.calls == []


def test_login_form_checks_input_before_calling_the_api(fake_api):
    app = start_app().run()
    submit_login(app, "not-an-email", "secret")
    assert app.error[0].value == "Enter a valid email address."
    assert fake_api.calls == []


def test_wrong_password_shows_feedback_and_stays_logged_out(fake_api):
    fake_api.add("POST", "/auth/login", 401, {"detail": "Invalid email or password."})
    app = start_app().run()
    submit_login(app, "ana@example.test", "wrong password")
    assert not app.exception
    assert app.error[0].value == "Incorrect email or password."
    assert titles(app) == ["Login"]
    assert "access_token" not in app.session_state
    assert fake_api.paths() == ["/auth/login"]


# Logging in


def test_login_opens_the_protected_pages_and_sends_the_token(fake_api):
    fake_api.add("POST", "/auth/login", 200, LOGIN_RESULT)
    fake_api.add("GET", "/auth/session", 200, ACCOUNT)
    fake_api.add("GET", "/maps/latest-pings", 200, EMPTY_PAGE)
    app = start_app().run()
    submit_login(app, " ana@example.test ", "right password")
    assert not app.exception
    assert titles(app) == ["Latest vehicle pings"]
    assert app.sidebar.button[0].label == "Logout"
    assert fake_api.paths() == ["/auth/login", "/auth/session", "/maps/latest-pings"]
    login_call, session_call, data_call = fake_api.calls
    assert login_call["json"] == {"email": "ana@example.test", "password": "right password"}
    assert session_call["headers"] == {"Authorization": f"Bearer {TOKEN}"}
    assert data_call["headers"] == {"Authorization": f"Bearer {TOKEN}"}


def test_logout_clears_the_session_and_page_state(fake_api):
    fake_api.add("GET", "/auth/session", 200, ACCOUNT)
    fake_api.add("GET", "/maps/latest-pings", 200, EMPTY_PAGE)
    app = start_app_with_token()
    app.session_state["tracking_latest_bbox"] = "-67.2,18.1,-67.05,18.3"
    app.run()
    assert titles(app) == ["Latest vehicle pings"]

    app.sidebar.button[0].click().run()
    assert not app.exception
    assert titles(app) == ["Login"]
    assert app.info[0].value == "You have been logged out."
    assert "access_token" not in app.session_state
    assert "tracking_latest_bbox" not in app.session_state


# Invalid or expired sessions


def test_rejected_token_returns_to_login_without_loading_data(fake_api):
    fake_api.add("GET", "/auth/session", 401, EXPIRED)
    app = start_app_with_token().run()
    assert not app.exception
    assert titles(app) == ["Login"]
    assert "expired" in app.info[0].value
    assert "access_token" not in app.session_state
    assert fake_api.paths() == ["/auth/session"]


def test_session_expiring_during_a_page_load_returns_to_login(fake_api):
    fake_api.add("GET", "/auth/session", 200, ACCOUNT)
    fake_api.add("GET", "/maps/latest-pings", 401, EXPIRED)
    app = start_app_with_token().run()
    assert not app.exception
    assert titles(app) == ["Login"]
    assert app.info[0].value == "Your session expired. Log in again."
    assert "access_token" not in app.session_state
    assert not app.dataframe


def test_unreachable_api_shows_an_error_and_no_protected_page(fake_api):
    fake_api.add_error("GET", "/auth/session", requests.ConnectionError())
    app = start_app_with_token().run()
    assert not app.exception
    assert app.error[0].value.startswith("Could not check your session: Could not connect to the API")
    assert titles(app) == []
    assert not app.sidebar.button
    # The token may still be valid once the API is back, so it is kept.
    assert app.session_state["access_token"] == TOKEN


# Signing up


def start_signup():
    """Return an AppTest that shows only the signup page."""
    return AppTest.from_string("import auth\nauth.signup_page()", default_timeout=15)


def submit_signup(app, email, password, confirm):
    """Fill in and submit the signup form."""
    app.text_input[0].set_value(email)
    app.text_input[1].set_value(password)
    app.text_input[2].set_value(confirm)
    app.button[0].click().run()


def test_signup_creates_the_account_through_the_api(fake_api):
    fake_api.add("POST", "/auth/signup", 201, ACCOUNT)
    app = start_signup().run()
    submit_signup(app, "Ana@Example.test", "a long password", "a long password")
    assert not app.exception
    assert app.success[0].value.startswith("Account created for ana@example.test.")
    assert fake_api.calls[0]["json"] == {"email": "Ana@Example.test", "password": "a long password"}


def test_signup_with_a_taken_email_explains_the_problem(fake_api):
    fake_api.add("POST", "/auth/signup", 409, {"detail": "An account with that email already exists."})
    app = start_signup().run()
    submit_signup(app, "ana@example.test", "pw", "pw")
    assert app.error[0].value == "An account with that email already exists. Log in instead."


def test_signup_rejected_by_the_api_shows_invalid_input(fake_api):
    fake_api.add("POST", "/auth/signup", 400, {"detail": "Enter a valid email and password."})
    app = start_signup().run()
    # Passes the app's email check, but the API only accepts ASCII addresses.
    submit_signup(app, "ána@example.test", "pw", "pw")
    assert app.error[0].value == "Enter a valid email and password."
    assert fake_api.paths() == ["/auth/signup"]


def test_signup_with_a_malformed_email_never_calls_the_api(fake_api):
    app = start_signup().run()
    submit_signup(app, "dfvdrnoeeno@.com", "a long password", "a long password")
    assert not app.exception
    assert app.error[0].value == "Enter a valid email address, like name@example.com."
    assert not app.success
    assert fake_api.calls == []


def test_signup_with_mismatched_passwords_never_calls_the_api(fake_api):
    app = start_signup().run()
    submit_signup(app, "ana@example.test", "one password", "another password")
    assert app.error[0].value == "The passwords do not match."
    assert fake_api.calls == []
