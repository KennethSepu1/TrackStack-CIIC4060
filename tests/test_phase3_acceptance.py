"""Phase III acceptance checks (#42) for maps, latest pings, breadcrumbs and daily counts.

They call the API with a TestClient against the local Docker database. Every
test runs inside one transaction that is rolled back, so fixture rows never
persist. docs/phase3_acceptance_checklist.md maps each test to the spec.
"""

import os
from contextlib import nullcontext

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from backend.dao import location_ping, parking_area, road_segment, trip
from backend.dao.user import UserDAO
from backend.main import app

# Downtown Mayagüez. In the official data, 7 vehicles have their latest ping
# here and all 30 have at least one older ping here.
LATEST_BBOX = "-67.15,18.18,-67.13,18.21"
# A smaller downtown box with 56 parking areas and 183 road segments.
MAP_BBOX = "-67.145,18.195,-67.135,18.205"
# Far from the official data, so only fixture rows can match.
FIXTURE_BBOX = "150,70,151,71"

MAP_LAYERS = {
    "parking": ("maps/parking-areas", "parking_area", "parking_area_id"),
    "roads": ("maps/road-segments", "road_segment", "road_id"),
}

LATEST_PINGS_SQL = """
    SELECT vehicle_id, ping_id, geom
    FROM (
        SELECT vehicle_id, ping_id, geom,
               row_number() OVER (PARTITION BY vehicle_id ORDER BY ts DESC, ping_id DESC) AS newest
        FROM projectfall2026.location_ping
        WHERE ts IS NOT NULL
    ) AS ranked
    WHERE newest = 1
"""


@pytest.fixture
def database(monkeypatch):
    """One Docker connection shared by the DAOs and rolled back after the test."""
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
        for dao_module in (location_ping, parking_area, road_segment, trip):
            monkeypatch.setattr(dao_module, "get_connection", lambda: nullcontext(connection))
        with connection.transaction(force_rollback=True):
            yield connection


@pytest.fixture
def client(monkeypatch):
    """A signed-in TestClient. Only the account lookup is stubbed."""
    monkeypatch.setenv("TRACKSTACK_SESSION_SECRET", "local acceptance test signing key only")
    account = {"user_id": 1, "email": "acceptance@example.test"}
    monkeypatch.setattr(UserDAO, "authenticate_user", lambda *_args, **_kwargs: account)
    with TestClient(app, base_url="http://localhost/api/v1/") as test_client:
        login = test_client.post("auth/login", json={"email": account["email"], "password": "unused"})
        test_client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        yield test_client


def fetch_all(client, path, params=None, page_size=25):
    """Follow limit and offset the way the Streamlit loader does."""
    items = []
    while True:
        response = client.get(path, params={**(params or {}), "limit": page_size, "offset": len(items)})
        assert response.status_code == 200, response.text
        page = response.json()
        items.extend(page["items"])
        if not page["items"] or len(items) >= page["count"]:
            assert len(items) == page["count"]
            return items


def envelope(bbox):
    return sql.SQL("ST_MakeEnvelope({}, 4326)").format(
        sql.SQL(", ").join(sql.Literal(float(value)) for value in bbox.split(","))
    )


def utc(value):
    return f"{value.isoformat()}Z"


# Latest pings


def test_latest_pings_show_one_newest_ping_per_vehicle(database, client):
    expected = database.execute(f"SELECT vehicle_id, ping_id FROM ({LATEST_PINGS_SQL}) AS latest").fetchall()

    items = fetch_all(client, "maps/latest-pings", page_size=7)

    vehicle_ids = [item["vehicle_id"] for item in items]
    assert len(vehicle_ids) == len(set(vehicle_ids))
    assert {(item["vehicle_id"], item["ping_id"]) for item in items} == set(expected)


def test_latest_ping_fields_come_from_the_ping_and_its_vehicle(database, client):
    items = fetch_all(client, "maps/latest-pings", page_size=1000)
    stored = database.execute(
        """
        SELECT ping.ping_id, ping.vehicle_id, vehicle.plate_number, ping.ts, ping.speed_kph
        FROM projectfall2026.location_ping AS ping
        JOIN projectfall2026.vehicle AS vehicle USING (vehicle_id)
        WHERE ping.ping_id = ANY(%s)
        """,
        ([item["ping_id"] for item in items],),
    ).fetchall()
    by_ping = {row[0]: row for row in stored}

    for item in items:
        ping_id, vehicle_id, plate_number, ts, speed_kph = by_ping[item["ping_id"]]
        assert item["vehicle_id"] == vehicle_id
        assert item["plate_number"] == plate_number
        assert item["ts"] == utc(ts)
        assert item["speed_kph"] == speed_kph


def test_latest_pings_bbox_ignores_older_pings_inside_the_box(database, client):
    box = envelope(LATEST_BBOX)
    latest_inside = {
        row[0] for row in database.execute(
            sql.SQL("SELECT vehicle_id FROM ({}) AS latest WHERE ST_Intersects(geom, {})").format(
                sql.SQL(LATEST_PINGS_SQL), box
            )
        )
    }
    any_ping_inside = {
        row[0] for row in database.execute(
            sql.SQL(
                "SELECT DISTINCT vehicle_id FROM projectfall2026.location_ping WHERE ST_Intersects(geom, {})"
            ).format(box)
        )
    }
    only_older_inside = any_ping_inside - latest_inside
    # The official data must contain the case the spec describes, or this test proves nothing.
    assert latest_inside and only_older_inside

    items = fetch_all(client, "maps/latest-pings", {"bbox": LATEST_BBOX}, page_size=3)

    shown = {item["vehicle_id"] for item in items}
    assert shown == latest_inside
    assert not shown & only_older_inside


# Parking areas and road segments


@pytest.mark.parametrize("layer", MAP_LAYERS)
def test_map_pages_return_exactly_the_bbox_matches(database, client, layer):
    path, table, id_field = MAP_LAYERS[layer]
    expected = [
        row[0] for row in database.execute(
            sql.SQL("SELECT {id} FROM projectfall2026.{table} WHERE ST_Intersects(geom, {box}) ORDER BY {id}").format(
                id=sql.Identifier(id_field), table=sql.Identifier(table), box=envelope(MAP_BBOX)
            )
        )
    ]
    assert len(expected) > 25  # spans several pages

    items = fetch_all(client, path, {"bbox": MAP_BBOX}, page_size=25)

    assert [item[id_field] for item in items] == expected
    assert all(item["geom"] is not None for item in items)
    past_the_end = client.get(path, params={"bbox": MAP_BBOX, "offset": len(expected)}).json()
    assert past_the_end["items"] == []
    assert past_the_end["count"] == len(expected)


def test_parking_bbox_keeps_corner_touch_and_covering_area_and_drops_near_miss(database, client):
    database.execute(
        """
        INSERT INTO projectfall2026.parking_area (parking_area_id, name, capacity, geom)
        VALUES
            (-303, 'Touches the box at one corner', 10,
             ST_GeomFromText('POLYGON((151 71,152 71,152 72,151 72,151 71))', 4326)),
            (-302, 'Covers the whole box', 20,
             ST_GeomFromText('POLYGON((149 69,152 69,152 72,149 72,149 69))', 4326)),
            (-301, 'Just east of the box', 30,
             ST_GeomFromText('POLYGON((151.0001 70.5,152 70.5,152 70.6,151.0001 70.6,151.0001 70.5))', 4326))
        """
    )

    items = fetch_all(client, "maps/parking-areas", {"bbox": FIXTURE_BBOX}, page_size=1)

    assert [(item["parking_area_id"], item["capacity"]) for item in items] == [(-303, 10), (-302, 20)]


def test_road_bbox_keeps_corner_touch_and_drops_near_miss(database, client):
    database.execute(
        """
        INSERT INTO projectfall2026.road_segment (road_id, name, speed_limit_kph, geom)
        VALUES
            (-302, 'Touches the box at one corner', 40,
             ST_GeomFromText('LINESTRING(151 71,152 72)', 4326)),
            (-301, 'Just east of the box', 50,
             ST_GeomFromText('LINESTRING(151.0001 70,151.0001 71)', 4326))
        """
    )

    items = fetch_all(client, "maps/road-segments", {"bbox": FIXTURE_BBOX}, page_size=1)

    assert [(item["road_id"], item["name"], item["speed_limit_kph"]) for item in items] == [
        (-302, "Touches the box at one corner", 40)
    ]


# Daily ping counts


def test_daily_counts_match_utc_day_ranges_and_add_up_to_all_pings(database, client):
    # Count each day with a half-open range instead of the DAO's ts::date cast.
    days = database.execute(
        """
        SELECT day::date,
               (SELECT count(*) FROM projectfall2026.location_ping
                WHERE ts >= day AND ts < day + interval '1 day')
        FROM generate_series(
            (SELECT min(ts)::date FROM projectfall2026.location_ping),
            (SELECT max(ts)::date FROM projectfall2026.location_ping),
            interval '1 day'
        ) AS day
        """
    ).fetchall()
    total = database.execute(
        "SELECT count(*) FROM projectfall2026.location_ping WHERE ts IS NOT NULL"
    ).fetchone()[0]

    items = fetch_all(client, "tracking/daily-ping-counts", page_size=1000)

    assert [(item["date"], item["ping_count"]) for item in items] == [
        (day.isoformat(), count) for day, count in days if count > 0
    ]
    assert sum(item["ping_count"] for item in items) == total


# Vehicle breadcrumb


def test_breadcrumb_is_chronological_and_links_each_ping_to_its_own_trips(database, client):
    # The breadcrumb route only accepts positive vehicle IDs, so use IDs far above the dataset.
    database.execute(
        "INSERT INTO projectfall2026.vehicle (vehicle_id, plate_number) VALUES (990301, 'Trail'), (990302, 'Other')"
    )
    # Ping IDs are deliberately out of time order.
    database.execute(
        """
        INSERT INTO projectfall2026.location_ping (ping_id, vehicle_id, ts, geom)
        SELECT ping_id, 990301, ts, ST_SetSRID(ST_MakePoint(150.5, 70.5), 4326)
        FROM (VALUES
            (-401, TIMESTAMP '2026-11-01 10:30:00'),
            (-402, TIMESTAMP '2026-11-01 10:10:00'),
            (-403, TIMESTAMP '2026-11-01 10:00:00'),
            (-404, TIMESTAMP '2026-11-01 10:20:00'),
            (-405, TIMESTAMP '2026-11-01 11:00:00'),
            (-406, TIMESTAMP '2026-11-01 09:59:59'),
            (-407, TIMESTAMP '2026-11-01 11:00:01')
        ) AS input(ping_id, ts)
        """
    )
    database.execute(
        """
        INSERT INTO projectfall2026.trip (trip_id, vehicle_id, start_ts, end_ts)
        VALUES
            (-501, 990301, TIMESTAMP '2026-11-01 09:50', TIMESTAMP '2026-11-01 10:15'),
            (-502, 990301, TIMESTAMP '2026-11-01 10:10', TIMESTAMP '2026-11-01 10:25'),
            (-503, 990301, TIMESTAMP '2026-11-01 10:45', TIMESTAMP '2026-11-01 11:30'),
            (-504, 990301, TIMESTAMP '2026-11-01 12:00', TIMESTAMP '2026-11-01 12:30'),
            (-505, 990302, TIMESTAMP '2026-11-01 09:00', TIMESTAMP '2026-11-01 12:00')
        """
    )
    interval = {"from_ts": "2026-11-01T10:00:00Z", "to_ts": "2026-11-01T11:00:00Z"}

    items = fetch_all(client, "tracking/vehicles/990301/breadcrumb", interval, page_size=2)

    assert [(item["ping_id"], item["ts"], item["trip_ids"]) for item in items] == [
        (-403, "2026-11-01T10:00:00Z", [-501]),
        (-402, "2026-11-01T10:10:00Z", [-502, -501]),
        (-404, "2026-11-01T10:20:00Z", [-502]),
        (-401, "2026-11-01T10:30:00Z", []),
        (-405, "2026-11-01T11:00:00Z", [-503]),
    ]


def test_breadcrumb_across_three_official_trips_matches_the_database(database, client):
    vehicle_id = database.execute(
        "SELECT vehicle_id FROM projectfall2026.trip GROUP BY vehicle_id ORDER BY count(*) DESC, vehicle_id LIMIT 1"
    ).fetchone()[0]
    trips = database.execute(
        "SELECT start_ts, end_ts FROM projectfall2026.trip WHERE vehicle_id = %s ORDER BY start_ts LIMIT 3",
        (vehicle_id,),
    ).fetchall()
    # From the middle of the first trip to the middle of the third.
    start = trips[0][0] + (trips[0][1] - trips[0][0]) / 2
    end = trips[2][0] + (trips[2][1] - trips[2][0]) / 2
    expected = database.execute(
        """
        SELECT ping.ping_id,
               coalesce(array_agg(trip.trip_id ORDER BY trip.trip_id)
                        FILTER (WHERE trip.trip_id IS NOT NULL), '{}')
        FROM projectfall2026.location_ping AS ping
        LEFT JOIN projectfall2026.trip AS trip
            ON trip.vehicle_id = ping.vehicle_id AND ping.ts BETWEEN trip.start_ts AND trip.end_ts
        WHERE ping.vehicle_id = %s AND ping.ts BETWEEN %s AND %s
        GROUP BY ping.ping_id, ping.ts
        ORDER BY ping.ts, ping.ping_id
        """,
        (vehicle_id, start, end),
    ).fetchall()

    items = fetch_all(
        client, f"tracking/vehicles/{vehicle_id}/breadcrumb", {"from_ts": utc(start), "to_ts": utc(end)}, page_size=100
    )

    assert [(item["ping_id"], item["trip_ids"]) for item in items] == [(ping_id, trip_ids) for ping_id, trip_ids in expected]
    assert len({trip_id for item in items for trip_id in item["trip_ids"]}) == 3


def test_breadcrumb_with_no_pings_in_range_is_empty_and_unknown_vehicle_is_404(client, database):
    interval = {"from_ts": "2020-01-01T00:00:00Z", "to_ts": "2020-01-02T00:00:00Z"}

    empty = client.get("tracking/vehicles/1/breadcrumb", params=interval)
    unknown = client.get("tracking/vehicles/999999999/breadcrumb", params=interval)

    assert empty.status_code == 200
    assert empty.json() == {"vehicle_id": 1, "items": [], "limit": 100, "offset": 0, "count": 0}
    assert unknown.status_code == 404
