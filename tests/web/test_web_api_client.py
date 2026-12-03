"""Test the shared API client against a fake HTTP layer: address, token, errors and pagination."""

import pytest

pytest.importorskip("streamlit")
requests = pytest.importorskip("requests")

import api_client  # noqa: E402
from fake_api import FakeResponse  # noqa: E402

TOKEN = "token-for-ana"
PINGS = "/maps/latest-pings"


class MissingSecretsFile:
    """Behaves like st.secrets when there is no secrets.toml."""

    def get(self, name):
        """Fail the way Streamlit does without a secrets file."""
        raise FileNotFoundError("No secrets found.")


def paged(rows, server_limit):
    """Answer like a list endpoint that never sends more than server_limit items per page."""

    def answer(params):
        offset = params["offset"]
        size = min(params["limit"], server_limit)
        body = {"items": rows[offset:offset + size], "limit": size, "offset": offset, "count": len(rows)}
        return FakeResponse(200, body)

    return answer


# Where the API is


def test_base_url_prefers_the_environment_variable(monkeypatch):
    monkeypatch.setenv("TRACKSTACK_API_URL", "http://env.test/")
    monkeypatch.setattr(api_client.st, "secrets", {"TRACKSTACK_API_URL": "http://secrets.test"})
    assert api_client.get_base_url() == "http://env.test"


def test_base_url_falls_back_to_the_secrets_file(monkeypatch):
    monkeypatch.delenv("TRACKSTACK_API_URL", raising=False)
    monkeypatch.setattr(api_client.st, "secrets", {"TRACKSTACK_API_URL": "https://secrets.test/"})
    assert api_client.get_base_url() == "https://secrets.test"


def test_base_url_defaults_to_the_local_api(monkeypatch):
    monkeypatch.delenv("TRACKSTACK_API_URL", raising=False)
    monkeypatch.setattr(api_client.st, "secrets", MissingSecretsFile())
    assert api_client.get_base_url() == "http://127.0.0.1:8000"


# One request


def test_protected_request_sends_the_token_and_a_timeout(fake_api):
    fake_api.add("GET", "/auth/session", 200, {"user_id": 1, "email": "ana@example.test"})
    account = api_client.request_json("GET", "/auth/session", token=TOKEN)
    assert account == {"user_id": 1, "email": "ana@example.test"}
    call = fake_api.calls[0]
    assert call["url"] == "http://api.test/api/v1/auth/session"
    assert call["headers"] == {"Authorization": f"Bearer {TOKEN}"}
    assert call["timeout"] == api_client.TIMEOUT_SECONDS


def test_public_request_sends_no_token(fake_api):
    fake_api.add("POST", "/auth/signup", 201, {"user_id": 1, "email": "ana@example.test"})
    api_client.request_json("POST", "/auth/signup", body={"email": "ana@example.test", "password": "pw"})
    assert fake_api.calls[0]["headers"] == {}
    assert fake_api.calls[0]["json"] == {"email": "ana@example.test", "password": "pw"}


@pytest.mark.parametrize(
    "error, message",
    [
        (requests.Timeout(), "The API took too long to respond. Try again in a moment."),
        (requests.ConnectionError(), "Could not connect to the API at http://api.test. Check that it is running."),
        (requests.TooManyRedirects(), "The request to the API failed. Try again."),
    ],
)
def test_network_failures_become_clear_errors(fake_api, error, message):
    fake_api.add_error("GET", PINGS, error)
    with pytest.raises(api_client.ApiError) as raised:
        api_client.request_json("GET", PINGS, token=TOKEN)
    assert str(raised.value) == message
    assert raised.value.status_code is None


def test_error_response_shows_the_api_detail(fake_api):
    fake_api.add("GET", PINGS, 400, {"detail": "Invalid bounding box."})
    with pytest.raises(api_client.ApiError) as raised:
        api_client.request_json("GET", PINGS, token=TOKEN)
    assert str(raised.value) == "Invalid bounding box."
    assert raised.value.status_code == 400


def test_error_response_without_json_gets_a_general_message(fake_api):
    fake_api.add("GET", PINGS, 502)
    with pytest.raises(api_client.ApiError, match=r"The API returned an error \(HTTP 502\)\."):
        api_client.request_json("GET", PINGS, token=TOKEN)


def test_success_response_that_is_not_json_is_an_error(fake_api):
    fake_api.add("GET", PINGS, 200)
    with pytest.raises(api_client.ApiError, match="not valid JSON"):
        api_client.request_json("GET", PINGS, token=TOKEN)


def test_401_with_a_token_means_the_session_expired(fake_api):
    fake_api.add("GET", "/auth/session", 401, {"detail": "Invalid or expired session."})
    with pytest.raises(api_client.SessionExpiredError):
        api_client.request_json("GET", "/auth/session", token=TOKEN)


def test_401_without_a_token_is_an_ordinary_error(fake_api):
    fake_api.add("POST", "/auth/login", 401, {"detail": "Invalid email or password."})
    with pytest.raises(api_client.ApiError) as raised:
        api_client.request_json("POST", "/auth/login", body={"email": "a@b.c", "password": "x"})
    assert raised.value.status_code == 401


def test_error_types_match_the_tracking_page_contract():
    assert issubclass(api_client.ApiError, RuntimeError)
    assert issubclass(api_client.NotFoundError, LookupError)
    # The tracking pages must not swallow an expired session.
    assert not issubclass(api_client.SessionExpiredError, (RuntimeError, LookupError))


# Every page of a list


def test_fetch_all_items_follows_every_page(fake_api):
    rows = [{"ping_id": number} for number in range(5)]
    fake_api.add_answer("GET", PINGS, paged(rows, server_limit=2))
    params = {"bbox": "-67.2,18.1,-67.05,18.3"}
    assert api_client.fetch_all_items(PINGS, params, TOKEN) == rows
    sent = [call["params"] for call in fake_api.calls]
    assert [page["offset"] for page in sent] == [0, 2, 4]
    assert all(page["limit"] == api_client.PAGE_SIZE for page in sent)
    assert all(page["bbox"] == params["bbox"] for page in sent)
    assert params == {"bbox": "-67.2,18.1,-67.05,18.3"}


def test_fetch_all_items_with_no_results_asks_once(fake_api):
    fake_api.add("GET", PINGS, 200, {"items": [], "limit": 1000, "offset": 0, "count": 0})
    assert api_client.fetch_all_items(PINGS, {}, TOKEN) == []
    assert len(fake_api.calls) == 1


def test_empty_page_before_the_count_is_reached_is_an_error(fake_api):
    fake_api.add("GET", PINGS, 200, {"items": [], "limit": 1000, "offset": 0, "count": 3})
    with pytest.raises(RuntimeError, match="empty page"):
        api_client.fetch_all_items(PINGS, {}, TOKEN)


def test_body_that_is_not_a_page_is_an_error(fake_api):
    fake_api.add("GET", PINGS, 200, {"rows": []})
    with pytest.raises(RuntimeError, match="missing its items or count"):
        api_client.fetch_all_items(PINGS, {}, TOKEN)


def test_unknown_vehicle_raises_lookup_error(fake_api):
    path = "/tracking/vehicles/999/breadcrumb"
    fake_api.add("GET", path, 404, {"detail": "Resource does not exist."})
    with pytest.raises(LookupError):
        api_client.fetch_all_items(path, {"from_ts": "a", "to_ts": "b"}, TOKEN)


def test_server_error_raises_runtime_error(fake_api):
    fake_api.add("GET", PINGS, 500, {"detail": "Database operation failed."})
    with pytest.raises(RuntimeError, match="Database operation failed."):
        api_client.fetch_all_items(PINGS, {}, TOKEN)


def test_session_expiring_between_pages_raises_session_expired(fake_api):
    first_page = paged([{"ping_id": 1}, {"ping_id": 2}], server_limit=1)

    def answer(params):
        if params["offset"] == 0:
            return first_page(params)
        return FakeResponse(401, {"detail": "Invalid or expired session."})

    fake_api.add_answer("GET", PINGS, answer)
    with pytest.raises(api_client.SessionExpiredError):
        api_client.fetch_all_items(PINGS, {}, TOKEN)
