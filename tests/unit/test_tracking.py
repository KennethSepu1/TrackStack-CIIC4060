"""Breadcrumb ordering, validation, and real-trip association at the HTTP boundary."""

from datetime import datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.dao.location_ping import LocationPingDAO
from backend.dao.trip import TripDAO
from backend.handler import tracking
from backend.handler.auth import Account
from backend.main import app
from backend.routes.auth import require_session

DAILY_COUNTS_PATH = "/api/v1/tracking/daily-ping-counts"
path = "/api/v1/tracking/vehicles/7/breadcrumb"
interval = {"from_ts": "2026-03-01T10:00:00-04:00", "to_ts": "2026-03-01T16:00:00Z"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, require_session, lambda: Account(user_id=1, email="test@example.test"))
    with TestClient(app) as test_client:
        yield test_client


def test_ordering_spans_dao_pages_and_uses_all_real_matches(client, monkeypatch):
    early = datetime(2026, 3, 1, 14)
    late = datetime(2026, 3, 1, 15)
    tie = {"ts": early, "geom": {"type": "Point", "coordinates": [-67, 18]}, "speed_kph": 12, "heading_deg": None}
    rows = [dict(tie, ping_id=1, ts=late), dict(tie, ping_id=2), dict(tie, ping_id=3)]
    trips = [
        {"trip_id": 5, "start_ts": early, "end_ts": early},
        {"trip_id": 8, "start_ts": early, "end_ts": early},
    ]
    monkeypatch.setattr(tracking, "_DAO_PAGE_SIZE", 2)
    monkeypatch.setattr(LocationPingDAO, "list_vehicle_pings", lambda _self, _id, limit, offset, **_: rows[offset:offset + limit])
    monkeypatch.setattr(TripDAO, "list_vehicle_trips", lambda _self, _id, limit, offset, **_: trips[offset:offset + limit])

    first = client.get(path, params={**interval, "limit": 2})
    second = client.get(path, params={**interval, "limit": 2, "offset": 2})
    assert first.status_code == second.status_code == 200
    assert first.json()["count"] == second.json()["count"] == 3
    assert [item["ping_id"] for item in first.json()["items"]] == [2, 3]
    assert first.json()["items"][0]["ts"] == "2026-03-01T14:00:00Z"
    assert first.json()["items"][0]["trip_ids"] == [5, 8]
    assert second.json()["items"][0]["ping_id"] == 1
    assert second.json()["items"][0]["trip_ids"] == []


def test_missing_and_empty_vehicles_are_distinct(client, monkeypatch):
    monkeypatch.setattr(LocationPingDAO, "list_vehicle_pings", Mock(side_effect=[None, []]))
    assert client.get(path, params=interval).status_code == 404
    empty = client.get(path, params=interval)
    assert empty.status_code == 200
    assert empty.json() == {"vehicle_id": 7, "items": [], "limit": 100, "offset": 0, "count": 0}


@pytest.mark.parametrize("identifier", ["not-an-id", "0", str(2**63)])
def test_invalid_vehicle_id_does_not_access_dao(client, identifier, monkeypatch):
    lookup = Mock()
    monkeypatch.setattr(LocationPingDAO, "list_vehicle_pings", lookup)
    assert client.get(path.replace("/7/", f"/{identifier}/"), params=interval).status_code == 400
    lookup.assert_not_called()


@pytest.mark.parametrize("updates", [{"to_ts": "2026-03-01T13:59:59Z"}, {"from_ts": "2026-03-01T14:00:00"}, {"to_ts": "2026-03-01T16:00:00+00:60"}])
def test_invalid_time_range_does_not_access_dao(client, updates, monkeypatch):
    lookup = Mock()
    monkeypatch.setattr(LocationPingDAO, "list_vehicle_pings", lookup)
    assert client.get(path, params={**interval, **updates}).status_code == 400
    lookup.assert_not_called()


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 1001}, {"offset": -1}])
def test_daily_counts_reject_invalid_pagination(client, monkeypatch, params):
    lookup = Mock()
    monkeypatch.setattr(LocationPingDAO, "list_daily_ping_counts", lookup)

    assert client.get(DAILY_COUNTS_PATH, params=params).status_code == 400
    lookup.assert_not_called()


def test_daily_counts_require_a_session():
    with TestClient(app) as test_client:
        assert test_client.get(DAILY_COUNTS_PATH).status_code == 401
