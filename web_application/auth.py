"""Signup and login screens, the session check that guards protected pages, and logout."""

import re

import streamlit as st

import api_client

USER_KEY = "user"
NOTICE_KEY = "auth_notice"
# The same limits the API applies to the signup and login body.
MAX_EMAIL_LENGTH = 254
MAX_PASSWORD_LENGTH = 1024
# name@domain.tld: text before the @, a domain name, then one or more ".ending" parts.
# No spaces or extra @ anywhere, and every part between dots must have text.
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")
INVALID_EMAIL_MESSAGE = "Enter a valid email address, like name@example.com."


def is_valid_email(email: str) -> bool:
    """Return True when the email looks like name@domain.tld."""
    return EMAIL_PATTERN.fullmatch(email) is not None


def credentials_problem(email: str, password: str) -> str | None:
    """Return a message describing invalid input, or None when the input looks valid."""
    if not email or not password:
        return "Enter your email and password."
    if "@" not in email or len(email) > MAX_EMAIL_LENGTH:
        return "Enter a valid email address."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"The password can have at most {MAX_PASSWORD_LENGTH} characters."
    return None


def signup_problem(email: str, password: str, confirm: str) -> str | None:
    """Return a message describing invalid signup input, or None when it looks valid."""
    # Signup is stricter than login, so an address like "name@.com" is never created.
    if email and not is_valid_email(email):
        return INVALID_EMAIL_MESSAGE
    problem = credentials_problem(email, password)
    if problem:
        return problem
    if password != confirm:
        return "The passwords do not match."
    return None


def login_error_message(error: api_client.ApiError) -> str:
    """Turn a failed login response into a message for the user."""
    if error.status_code == 401:
        return "Incorrect email or password."
    if error.status_code == 400:
        return "Enter a valid email and password."
    return str(error)


def signup_error_message(error: api_client.ApiError) -> str:
    """Turn a failed signup response into a message for the user."""
    if error.status_code == 409:
        return "An account with that email already exists. Log in instead."
    if error.status_code == 400:
        return "Enter a valid email and password."
    return str(error)


def start_session(login_result: dict) -> None:
    """Remember the token and account from a successful login in this browser session."""
    st.session_state[api_client.TOKEN_KEY] = login_result["access_token"]
    st.session_state[USER_KEY] = login_result["user"]


def end_session(notice: str) -> None:
    """Forget the session and every saved value, then rerun the app at the login page."""
    # Clearing all of session_state also drops page filters and results, so
    # nothing from this user is left for the next person who logs in here.
    st.session_state.clear()
    # The app does not cache protected data; clearing the cache is a safety net.
    st.cache_data.clear()
    st.session_state[NOTICE_KEY] = notice
    st.rerun()


def has_valid_session() -> bool:
    """Return True only when the API accepts the saved token (GET /auth/session)."""
    token = st.session_state.get(api_client.TOKEN_KEY)
    if token is None:
        return False
    try:
        account = api_client.request_json("GET", "/auth/session", token=token)
    except api_client.SessionExpiredError:
        # end_session() reruns the app, so nothing below runs in this case.
        end_session("Your session expired or is no longer valid. Log in again.")
    except api_client.ApiError as error:
        # The token may still be good, so keep it, but show nothing protected.
        st.error(f"Could not check your session: {error}")
        st.stop()
    st.session_state[USER_KEY] = account
    return True


def show_notice() -> None:
    """Show the message left by the last logout or expired session, once."""
    notice = st.session_state.pop(NOTICE_KEY, None)
    if notice:
        st.info(notice)


def show_logout_button() -> None:
    """Show who is logged in and a Logout button in the sidebar."""
    user = st.session_state.get(USER_KEY, {})
    st.sidebar.caption(f"Logged in as {user.get('email', '')}")
    if st.sidebar.button("Logout"):
        end_session("You have been logged out.")


def log_in(email: str, password: str) -> None:
    """Send the credentials to POST /auth/login and start a session when they are correct."""
    problem = credentials_problem(email, password)
    if problem:
        st.error(problem)
        return
    try:
        with st.spinner("Logging in..."):
            result = api_client.request_json(
                "POST", "/auth/login", body={"email": email, "password": password}
            )
    except api_client.ApiError as error:
        st.error(login_error_message(error))
        return
    start_session(result)
    # Rerun so app.py shows the protected pages.
    st.rerun()


def sign_up(email: str, password: str, confirm: str) -> None:
    """Create an account with POST /auth/signup and report the result."""
    problem = signup_problem(email, password, confirm)
    if problem:
        st.error(problem)
        return
    try:
        with st.spinner("Creating your account..."):
            account = api_client.request_json(
                "POST", "/auth/signup", body={"email": email, "password": password}
            )
    except api_client.ApiError as error:
        st.error(signup_error_message(error))
        return
    st.success(f"Account created for {account['email']}. Open Login in the sidebar to sign in.")


def login_page() -> None:
    """Show the login form."""
    st.title("Login")
    show_notice()
    with st.form("login_form"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in")
    if submitted:
        log_in(email.strip(), password)


def signup_page() -> None:
    """Show the signup form."""
    st.title("Sign up")
    with st.form("signup_form"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        confirm = st.text_input("Confirm password", type="password")
        submitted = st.form_submit_button("Create account")
    if submitted:
        sign_up(email.strip(), password, confirm)
