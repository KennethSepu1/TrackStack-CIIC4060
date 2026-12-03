# Phase III DAO integration

Run `scripts/setup_test_db.sh` and set `DATABASE_URL` as shown in the README.
The script loads the official dataset and applies both schema migrations.

## Registration and login (#32 → #35, #38)

The FastAPI authentication handler can import `UserDAO` and
`DuplicateEmailError` from `backend.dao.user`.

| DAO call | Result |
| --- | --- |
| `create_user(email=..., password=...)` | `{"user_id": ..., "email": ...}`. Raises `DuplicateEmailError` for an existing email and `ValueError` for invalid input. Catch `DuplicateEmailError` first. |
| `authenticate_user(email=..., password=...)` | The same safe user fields on success. Returns `None` for invalid credentials. |

Email is the account identifier and is trimmed and lowercased. The handler
defines the HTTP responses and session behavior. Streamlit calls those HTTP
operations to register and log in. See the [database changelog](database_changelog.md)
for the migration and storage contract.

## Map data (#33 → #36, #39, #40)

The FastAPI map handlers can call these DAO methods with `limit`, `offset`,
and an optional `bbox=(min_lon, min_lat, max_lon, max_lat)` in WGS84.
The bounds are inclusive. Polygons and lines match if they intersect the box.

| Map | List query | Matching total | Geometry and popup fields |
| --- | --- | --- | --- |
| Latest pings | `LocationPingDAO.list_latest_vehicle_pings(...)` | `count_latest_vehicle_pings(bbox=...)` | `geom` (Point), `vehicle_id`, `plate_number`, `ping_id`, `ts`, `speed_kph` |
| Parking | `ParkingAreaDAO.list_parking_areas(..., include_geometry=True)` | `count_parking_areas(...)` | `geom` (Polygon), `parking_area_id`, `capacity` |
| Roads | `RoadSegmentDAO.list_road_segments(..., include_geometry=True)` | `count_road_segments(...)` | `geom` (LineString), `road_id`, `name`, `speed_limit_kph` |

Pass the same filters to the list and count methods. Latest pings are ordered
by `vehicle_id`. The DAO selects the greatest timestamp per vehicle, breaks ties
with the greatest `ping_id`, then filters the selected record by geometry and
bbox. A vehicle without a mappable latest ping is omitted.

Parking and road records are ordered by their IDs. Without a bbox, rows with
missing geometry can have `geom=None`. Streamlit can use one collection of
drawable records for both the map and the table. For the Phase III API, use
additive map routes so existing Phase II clients keep their response contracts.

## Daily ping counts

`LocationPingDAO.list_daily_ping_counts(limit=..., offset=...)` returns `date`
(a Python `datetime.date`) and `ping_count` (an integer) in ascending date order.
`count_daily_ping_days()` gives the total number of dates before pagination.
Use the ISO `YYYY-MM-DD` representation when serializing each date for the API.

Each `location_ping.ts` is stored as a timestamp without time zone representing
UTC. The DAO casts it directly to a date, so a ping at midnight starts the next
UTC day regardless of the database session time zone. Rows with a missing `ts`
are skipped. Dates with at least one recorded ping appear in the result.
