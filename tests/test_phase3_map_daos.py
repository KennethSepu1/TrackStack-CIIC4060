"""Regression tests for the Phase III queries against local Docker PostGIS."""

import os
from contextlib import nullcontext
from datetime import datetime, time, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict

from backend.dao import location_ping, parking_area, road_segment, trip
from backend.dao.user import UserDAO
from backend.main import app

# The official tracking dataset is far from this region.
MAP_BBOX = (150, 70, 151, 71)
EMPTY_BBOX = (155, 70, 156, 71)


@pytest.fixture
def database(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run Docker integration tests")
    options = conninfo_to_dict(url)
    if (
        options.get("host") not in {"127.0.0.1", "localhost", "::1"}
        or options.get("dbname") != "ciic4060_test"
        or "hostaddr" in options
        or "service" in options
    ):
        pytest.fail("Tests require a loopback host and database ciic4060_test")

    loopback = "::1" if options["host"] == "::1" else "127.0.0.1"
    with psycopg.connect(url, hostaddr=loopback, connect_timeout=15) as connection:
        def fixture_connection():
            return nullcontext(connection)

        for dao_module in (location_ping, parking_area, road_segment, trip):
            monkeypatch.setattr(dao_module, "get_connection", fixture_connection)
        with connection.transaction(force_rollback=True):
            yield connection


@pytest.fixture
def map_client(monkeypatch):
    monkeypatch.setenv("TRACKSTACK_SESSION_SECRET", "test signing key never used for deployment")
    monkeypatch.setattr(
        UserDAO, "authenticate_user", lambda *_args, **_kwargs: {"user_id": 1, "email": "map@example.test"}
    )
    with TestClient(app) as client:
        login = client.post("/api/v1/auth/login", json={"email": "map@example.test", "password": "test password"})
        client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        yield client


def test_latest_vehicle_pings_select_before_filtering_and_pagination(database, map_client):
    database.execute(
        """
        INSERT INTO projectfall2026.vehicle (vehicle_id, plate_number)
        VALUES (-107, 'Empty geometry'), (-106, 'Latest outside'),
               (-105, 'Boundary'), (-104, 'Tie'), (-103, 'No pings'),
               (-102, 'No timestamp'), (-101, 'No geometry')
        """
    )
    database.execute(
        """
        INSERT INTO projectfall2026.location_ping
            (ping_id, vehicle_id, ts, geom, speed_kph)
        SELECT ping_id, vehicle_id, ts, ST_GeomFromText(wkt, 4326), speed_kph
        FROM (VALUES
            (-211, -107, TIMESTAMP '2026-11-01 13:00', 'POINT EMPTY', 5),
            (-210, -106, TIMESTAMP '2026-11-01 12:00', 'POINT(150.5 70.5)', 10),
            (-209, -106, TIMESTAMP '2026-11-01 13:00', 'POINT(152 70.5)', 12),
            (-208, -105, TIMESTAMP '2026-11-01 13:00', 'POINT(150 70)', 20),
            (-207, -105, NULL, 'POINT(152 70.5)', 25),
            (-206, -104, TIMESTAMP '2026-11-01 13:00', 'POINT(152 70.5)', 30),
            (-205, -104, TIMESTAMP '2026-11-01 13:00', 'POINT(150.5 70.5)', 35),
            (-204, -102, NULL, 'POINT(150.5 70.5)', 40),
            (-203, -101, TIMESTAMP '2026-11-01 12:00', 'POINT(150.5 70.5)', 45),
            (-202, -101, TIMESTAMP '2026-11-01 13:00', NULL, 50)
        ) AS input(ping_id, vehicle_id, ts, wkt, speed_kph)
        """
    )

    dao = location_ping.LocationPingDAO()
    first_page = dao.list_latest_vehicle_pings(limit=1, offset=0, bbox=MAP_BBOX)
    second_page = dao.list_latest_vehicle_pings(limit=1, offset=1, bbox=MAP_BBOX)
    assert first_page == [
        {
            "vehicle_id": -105,
            "plate_number": "Boundary",
            "ping_id": -208,
            "ts": datetime(2026, 11, 1, 13),
            "speed_kph": 20.0,
            "geom": {"type": "Point", "coordinates": [150, 70]},
        }
    ]
    assert [(row["vehicle_id"], row["ping_id"]) for row in second_page] == [(-104, -205)]
    assert dao.count_latest_vehicle_pings(bbox=MAP_BBOX) == 2
    assert dao.list_latest_vehicle_pings(limit=1, offset=2, bbox=MAP_BBOX) == []
    assert dao.count_latest_vehicle_pings(bbox=EMPTY_BBOX) == 0
    assert dao.list_latest_vehicle_pings(limit=1, offset=0, bbox=EMPTY_BBOX) == []

    unfiltered = dao.list_latest_vehicle_pings(limit=3, offset=0)
    assert [(row["vehicle_id"], row["ping_id"]) for row in unfiltered] == [
        (-106, -209),
        (-105, -208),
        (-104, -205),
    ]

    params = {"bbox": ",".join(map(str, MAP_BBOX)), "limit": 1}
    latest_path = "/api/v1/maps/latest-pings"
    first = map_client.get(latest_path, params=params)
    second = map_client.get(latest_path, params={**params, "offset": 1})
    third = map_client.get(latest_path, params={**params, "offset": 2})
    assert first.status_code == second.status_code == third.status_code == 200
    assert first.json() == {
        "items": [{**first_page[0], "ts": "2026-11-01T13:00:00Z"}],
        "limit": 1, "offset": 0, "count": 2,
    }
    assert second.json()["count"] == 2
    assert [row["vehicle_id"] for row in second.json()["items"]] == [-104]
    assert third.json()["items"] == []


def test_parking_map_returns_intersecting_polygons_and_popup_fields(database, map_client):
    database.execute(
        """
        INSERT INTO projectfall2026.parking_area (parking_area_id, name, capacity, geom)
        VALUES
            (-103, 'Phase III test boundary parking', 25,
             ST_GeomFromText('POLYGON((149 70.25,150 70.25,150 70.75,149 70.75,149 70.25))', 4326)),
            (-102, 'Phase III test inside parking', 30,
             ST_GeomFromText('POLYGON((150.25 70.25,150.75 70.25,150.75 70.75,150.25 70.25,150.25 70.25))', 4326)),
            (-101, 'Phase III test outside parking', 35,
             ST_GeomFromText('POLYGON((152 70.25,153 70.25,153 70.75,152 70.75,152 70.25))', 4326))
        """
    )

    dao = parking_area.ParkingAreaDAO()
    filters = {"name": "phase iii test", "bbox": MAP_BBOX}
    first_page = dao.list_parking_areas(limit=1, offset=0, include_geometry=True, **filters)
    second_page = dao.list_parking_areas(limit=1, offset=1, include_geometry=True, **filters)
    assert len(first_page) == 1
    assert first_page[0]["parking_area_id"] == -103
    assert first_page[0]["capacity"] == 25
    assert first_page[0]["geom"] == {
        "type": "Polygon",
        "coordinates": [[[149, 70.25], [150, 70.25], [150, 70.75], [149, 70.75], [149, 70.25]]],
    }
    assert [row["parking_area_id"] for row in second_page] == [-102]
    assert dao.count_parking_areas(**filters) == 2
    assert dao.list_parking_areas(limit=1, offset=2, include_geometry=True, **filters) == []
    assert "geom" not in dao.list_parking_areas(limit=1, offset=0, **filters)[0]
    result = map_client.get("/api/v1/maps/parking-areas", params={"bbox": ",".join(map(str, MAP_BBOX))})
    assert result.status_code == 200
    assert result.json()["count"] == 2
    assert result.json()["items"] == first_page + second_page


def test_road_map_returns_intersecting_lines_and_popup_fields(database, map_client):
    database.execute(
        """
        INSERT INTO projectfall2026.road_segment (road_id, name, speed_limit_kph, geom)
        VALUES
            (-103, 'Phase III test crossing road', 55,
             ST_GeomFromText('LINESTRING(149.5 70.5,151.5 70.5)', 4326)),
            (-102, 'Phase III test boundary road', 65,
             ST_GeomFromText('LINESTRING(150 71,151 71)', 4326)),
            (-101, 'Phase III test outside road', 75,
             ST_GeomFromText('LINESTRING(152 70.5,153 70.5)', 4326))
        """
    )

    dao = road_segment.RoadSegmentDAO()
    filters = {"name": "phase iii test", "bbox": MAP_BBOX}
    first_page = dao.list_road_segments(limit=1, offset=0, include_geometry=True, **filters)
    second_page = dao.list_road_segments(limit=1, offset=1, include_geometry=True, **filters)
    assert len(first_page) == 1
    assert first_page[0]["road_id"] == -103
    assert first_page[0]["name"] == "Phase III test crossing road"
    assert first_page[0]["speed_limit_kph"] == 55
    assert first_page[0]["geom"] == {
        "type": "LineString",
        "coordinates": [[149.5, 70.5], [151.5, 70.5]],
    }
    assert [row["road_id"] for row in second_page] == [-102]
    assert dao.count_road_segments(**filters) == 2
    assert dao.list_road_segments(limit=1, offset=2, include_geometry=True, **filters) == []
    assert "geom" not in dao.list_road_segments(limit=1, offset=0, **filters)[0]
    params = {"bbox": ",".join(map(str, MAP_BBOX))}
    result = map_client.get("/api/v1/maps/road-segments", params=params)
    assert result.status_code == 200
    assert result.json()["count"] == 2
    assert result.json()["items"] == first_page + second_page
    assert map_client.get("/api/v1/road-segments/geojson", params=params).status_code == 400


@pytest.mark.parametrize("query", ["bbox=invalid", "bbox=1,1,1,2", "bbox=nan,0,1,1", "limit=0", "limit=1001", "offset=-1"])
def test_map_query_validation_does_not_require_database(map_client, query):
    assert map_client.get(f"/api/v1/maps/latest-pings?{query}").status_code == 400


def test_map_requires_authentication():
    with TestClient(app) as client:
        assert client.get("/api/v1/maps/latest-pings").status_code == 401


def test_breadcrumb_page_matches_official_ping_and_trip_rows(database, map_client):
    ping_rows = database.execute(
        """
        SELECT vehicle_id, ping_id, ts FROM projectfall2026.location_ping
        WHERE vehicle_id = (
            SELECT vehicle_id FROM projectfall2026.location_ping
            WHERE vehicle_id > 0 AND ts IS NOT NULL
            GROUP BY vehicle_id ORDER BY count(*) DESC, vehicle_id LIMIT 1
        ) AND ts IS NOT NULL
        ORDER BY ts, ping_id
        """
    ).fetchall()
    vehicle_id = ping_rows[0][0]
    params = {"from_ts": f"{ping_rows[0][2].isoformat()}Z", "to_ts": f"{ping_rows[-1][2].isoformat()}Z", "limit": 2}
    path = f"/api/v1/tracking/vehicles/{vehicle_id}/breadcrumb"
    first = map_client.get(path, params=params)
    second = map_client.get(path, params={**params, "offset": 2})
    assert first.status_code == second.status_code == 200
    assert first.json()["count"] == len(ping_rows)
    items = first.json()["items"] + second.json()["items"]
    assert [item["ping_id"] for item in items] == [row[1] for row in ping_rows[:4]]
    for item, (_, _, ts) in zip(items, ping_rows[:4], strict=True):
        matches = database.execute(
            """SELECT trip_id FROM projectfall2026.trip
            WHERE vehicle_id = %s AND %s BETWEEN start_ts AND end_ts ORDER BY trip_id""",
            (vehicle_id, ts),
        ).fetchall()
        assert item["trip_ids"] == [match[0] for match in matches]


def test_daily_ping_counts_match_official_dataset(database):
    expected = database.execute(
        """
        SELECT date_trunc('day', ts)::date AS ping_day, count(ts)
        FROM projectfall2026.location_ping
        WHERE ts IS NOT NULL
        GROUP BY ping_day
        ORDER BY ping_day
        """
    ).fetchall()
    assert expected

    dao = location_ping.LocationPingDAO()
    rows = dao.list_daily_ping_counts(limit=len(expected), offset=0)
    assert [(row["date"], row["ping_count"]) for row in rows] == expected
    assert dao.count_daily_ping_days() == len(expected)


def test_daily_ping_counts_api_returns_every_official_date(database, map_client):
    expected = database.execute(
        """
        SELECT date_trunc('day', ts)::date AS ping_day, count(ts)
        FROM projectfall2026.location_ping
        WHERE ts IS NOT NULL
        GROUP BY ping_day
        ORDER BY ping_day
        """
    ).fetchall()
    assert len(expected) > 1

    path = "/api/v1/tracking/daily-ping-counts"
    limit = 2
    items = []
    for offset in range(0, len(expected), limit):
        result = map_client.get(path, params={"limit": limit, "offset": offset})
        assert result.status_code == 200
        page = result.json()
        assert (page["limit"], page["offset"], page["count"]) == (limit, offset, len(expected))
        items.extend(page["items"])

    assert items == [
        {"date": day.isoformat(), "ping_count": count} for day, count in expected
    ]
    empty = map_client.get(path, params={"offset": len(expected)})
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "limit": 100, "offset": len(expected), "count": len(expected)}


def test_daily_ping_counts_page_at_utc_midnight_in_non_utc_session(database):
    before, day_count = database.execute(
        """
        SELECT max(ts)::date, count(DISTINCT date_trunc('day', ts))
        FROM projectfall2026.location_ping
        """
    ).fetchone()
    first_day = before + timedelta(days=1)
    second_day = first_day + timedelta(days=1)
    just_before_midnight = datetime.combine(first_day, time.max)
    midnight = datetime.combine(second_day, time.min)
    just_after_midnight = midnight + timedelta(microseconds=1)

    database.execute("SET LOCAL TIME ZONE 'America/Los_Angeles'")
    database.execute(
        """
        INSERT INTO projectfall2026.location_ping (ping_id, ts)
        VALUES (-113, %s), (-112, %s), (-111, %s), (-110, NULL)
        """,
        (just_before_midnight, midnight, just_after_midnight),
    )

    dao = location_ping.LocationPingDAO()
    assert dao.list_daily_ping_counts(limit=1, offset=day_count) == [
        {"date": first_day, "ping_count": 1}
    ]
    assert dao.list_daily_ping_counts(limit=1, offset=day_count + 1) == [
        {"date": second_day, "ping_count": 2}
    ]
    assert dao.count_daily_ping_days() == day_count + 2
    assert dao.list_daily_ping_counts(limit=1, offset=day_count + 2) == []
