"""Shared HTTP client for the TrackStack REST API, the frontend's only source of data."""

import os
from collections.abc import Mapping
from typing import Any

import requests
import streamlit as st

import helpers

DEFAULT_API_URL = "http://127.0.0.1:8000"
API_PREFIX = "/api/v1"
# (connect, read) limits in seconds. Render's free tier can take about a minute to wake up.
TIMEOUT_SECONDS = (10, 90)
# The largest page the Phase III list endpoints accept.
PAGE_SIZE = 1000
TOKEN_KEY = "access_token"


class ApiError(RuntimeError):
    """A failed API request, with a message that is safe to show to the user."""

    def __init__(self, message: str, status_code: int | None = None):
        """Keep the message and the HTTP status (None when no response arrived)."""
        super().__init__(message)
        self.status_code = status_code


class NotFoundError(LookupError):
    """The API answered 404 for the requested resource."""


# Not a RuntimeError on purpose: the tracking pages catch RuntimeError, and this
# error must reach app.py so the user is sent back to the login page.
class SessionExpiredError(Exception):
    """The API rejected the saved token, so the user has to log in again."""


def _read_secret(name: str) -> str | None:
    """Return a value from .streamlit/secrets.toml, or None when there is no secrets file."""
    try:
        return st.secrets.get(name)
    except FileNotFoundError:
        return None


def get_base_url() -> str:
    """Return the API address from the environment, the secrets file, or the local default."""
    # The environment variable comes first so one run can point somewhere else
    # (for example the local API) without editing the secrets file.
    url = os.environ.get("TRACKSTACK_API_URL")
    if not url:
        url = _read_secret("TRACKSTACK_API_URL")
    if not url:
        url = DEFAULT_API_URL
    return url.rstrip("/")


def _error_detail(response: requests.Response) -> str:
    """Return the API's error message, or a general one when the body has none."""
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and isinstance(body.get("detail"), str):
        return body["detail"]
    return f"The API returned an error (HTTP {response.status_code})."


def _read_response(response: requests.Response, token: str | None) -> Any:
    """Return the JSON body of a successful response, or raise a clear error."""
    # A 401 on a request that carried a token means the token is no longer valid.
    # A 401 without a token (a failed login) is an ordinary error.
    if response.status_code == 401 and token is not None:
        raise SessionExpiredError(_error_detail(response))
    if response.status_code >= 400:
        raise ApiError(_error_detail(response), response.status_code)
    try:
        return response.json()
    except ValueError:
        raise ApiError("The API sent a response that is not valid JSON.", response.status_code) from None


def request_json(
    method: str,
    path: str,
    token: str | None = None,
    body: dict | None = None,
    params: Mapping[str, Any] | None = None,
) -> Any:
    """Send one request to a path under /api/v1 and return the decoded JSON body."""
    url = get_base_url() + API_PREFIX + path
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.request(
            method, url, headers=headers, json=body, params=params, timeout=TIMEOUT_SECONDS
        )
    except requests.Timeout:
        raise ApiError("The API took too long to respond. Try again in a moment.") from None
    except requests.ConnectionError:
        raise ApiError(f"Could not connect to the API at {get_base_url()}. Check that it is running.") from None
    except requests.RequestException:
        raise ApiError("The request to the API failed. Try again.") from None
    return _read_response(response, token)


def _get_page(path: str, params: Mapping[str, Any], token: str, offset: int) -> tuple[list[dict], int]:
    """Request the page that starts at offset and return its items and the total count."""
    page_params = dict(params)
    page_params["limit"] = PAGE_SIZE
    page_params["offset"] = offset
    try:
        body = request_json("GET", path, token=token, params=page_params)
    except ApiError as error:
        # The tracking pages show "Vehicle not found" when the loader raises LookupError.
        if error.status_code == 404:
            raise NotFoundError(str(error)) from None
        raise
    try:
        return helpers.read_page(body)
    except ValueError as error:
        raise ApiError(str(error)) from None


def fetch_all_items(path: str, params: Mapping[str, Any], token: str) -> list[dict]:
    """Request every page of a protected list endpoint and return all items in API order."""
    items = []
    while True:
        # The next offset is the number of items received so far.
        page_items, count = _get_page(path, params, token, offset=len(items))
        items.extend(page_items)
        if len(items) >= count:
            return items
        if not page_items:
            # Stop instead of asking for the same page forever.
            raise ApiError("The API returned an empty page before sending every result.")


def load_items(path: str, params: Mapping[str, Any]) -> list[dict]:
    """Page loader for protected pages: every item from a list endpoint, using the session token."""
    token = st.session_state.get(TOKEN_KEY)
    if token is None:
        raise SessionExpiredError("Log in to continue.")
    with st.spinner("Loading data from the TrackStack API..."):
        return fetch_all_items(path, params, token)
