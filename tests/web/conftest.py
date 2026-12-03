"""Shared setup for the frontend tests: import paths and a fake API."""

import sys
from pathlib import Path

import pytest

from fake_api import BASE_URL, FakeApi

# streamlit run puts the app's folder on sys.path; do the same so tests can
# import api_client, auth and helpers exactly as app.py does.
WEB_APP_DIR = Path(__file__).resolve().parents[2] / "web_application"
sys.path.insert(0, str(WEB_APP_DIR))


@pytest.fixture
def fake_api(monkeypatch):
    """Replace requests.request with a FakeApi so no test reaches a real server."""
    requests = pytest.importorskip("requests")
    api = FakeApi()
    monkeypatch.setenv("TRACKSTACK_API_URL", BASE_URL)
    monkeypatch.setattr(requests, "request", api)
    return api
