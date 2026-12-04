# Phase III acceptance checklist

Each Mandatory Acceptance Criterion from the Phase III spec (pp. 7–8) is listed below, with the automated tests that cover it and a short manual check to repeat on the cloud deployment (#41).

- **Local result** comes from the automated tests, run on 2026-12-03 against the local Docker database. The manual checks have not been run locally.
- **Cloud result** comes from the 2026-12-03 checks on the live services in the [cloud run log](#cloud-run-log): manual checks on the web app, the #41 rollout run, and read-only API checks. `Open` means the check has not passed on the cloud yet. Failures are logged under [Failures and retests](#failures-and-retests).

## How to run

### Local, against Docker

Write tests run only here.

```sh
scripts/setup_test_db.sh
export TEST_DATABASE_URL='postgresql://etl_test:local_test_only@127.0.0.1:55433/ciic4060_test'
python -m pytest tests -q --ignore=tests/api
```

In a second terminal, start the API on the Docker database, then run the Phase II suite with writes enabled:

```sh
export DATABASE_URL="$TEST_DATABASE_URL"
export TRACKSTACK_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

ALLOW_WRITES=1 python -m pytest tests/api -q
```

Make sure the API you test was started with the Docker `DATABASE_URL`. `ALLOW_WRITES` only checks that the API address is local. It does not check which database that API uses.

### Cloud, read-only

```sh
API_BASE_URL=https://trackstack-api-lh8d.onrender.com python -m pytest tests/api -q
```

Write tests skip themselves for any address that isn't local, so this run only reads data. Never run the Docker-backed tests or `ALLOW_WRITES=1` against Render.

### Test files

| Short name | File |
| --- | --- |
| `acceptance` | [tests/test_phase3_acceptance.py](../tests/test_phase3_acceptance.py) |
| `acceptance_auth` | [tests/test_phase3_acceptance_auth.py](../tests/test_phase3_acceptance_auth.py) |
| `rules` | [tests/test_project_rules.py](../tests/test_project_rules.py) |
| `map_daos` | [tests/test_phase3_map_daos.py](../tests/test_phase3_map_daos.py) |
| `user_dao` | [tests/test_user_dao.py](../tests/test_user_dao.py) |
| `unit/…` | [tests/unit/](../tests/unit/), with no database needed |
| `web/…` | [tests/web/](../tests/web/), using a fake API and Streamlit `AppTest` |
| `api/` | [tests/api/](../tests/api/), with HTTP requests to a running API |

## Checklist

| # | Criterion | Automated evidence | Manual check | Local result | Cloud result |
| --- | --- | --- | --- | --- | --- |
| 1 | A new user can sign up in the cloud frontend, and the API persists the user in the cloud database | `user_dao::test_api_registers_and_authenticates_persisted_account`<br>`acceptance_auth::test_duplicate_signup_ignores_case_and_spaces_and_keeps_the_first_password`<br>`acceptance_auth::test_invalid_signup_returns_400_and_stores_nothing` (6 cases)<br>`web/test_web_app.py::test_signup_*` (5 tests) | [M1](#m1-sign-up) | Pass | Pass 2026-12-03 (manual) |
| 2 | An existing user can log in, and protected features can't be reached before login | `acceptance_auth::test_unknown_email_and_wrong_password_get_the_same_401`<br>`acceptance_auth::test_protected_endpoints_reject_a_missing_or_bad_token` (6 endpoints × 4 token types)<br>`acceptance_auth::test_real_account_session_opens_data_until_it_expires_or_is_dropped`<br>`unit/test_auth.py` (4 tests)<br>`web/test_web_app.py::test_logged_out_visitor_only_sees_login`, `test_login_opens_the_protected_pages_and_sends_the_token`, `test_logout_clears_the_session_and_page_state`, `test_rejected_token_returns_to_login_without_loading_data`, `test_session_expiring_during_a_page_load_returns_to_login` | [M2](#m2-login-gate) | Pass | Pass 2026-12-03 (manual). Protected API routes return 401 without a token |
| 3 | The map shows the parking areas from the API | `map_daos::test_parking_map_returns_intersecting_polygons_and_popup_fields`<br>`web/test_web_map_views.py::test_parking_without_a_bbox_shows_every_area_with_a_shape`, `test_the_real_map_chart_renders` | [M3](#m3-parking-areas) | Pass | Pass 2026-12-03 (manual): 224 areas |
| 4 | Selecting a parking area shows its ID and capacity | `web/test_web_map_views.py::test_selecting_a_parking_area_shows_its_id_and_capacity`, `test_a_click_left_from_an_older_filter_shows_no_details` | [M3](#m3-parking-areas) | Pass | Pass 2026-12-03 (manual) |
| 5 | The parking bbox filter takes coordinates and restricts the results | `acceptance::test_map_pages_return_exactly_the_bbox_matches[parking]` (official data, 56 areas over 3 pages)<br>`acceptance::test_parking_bbox_keeps_corner_touch_and_covering_area_and_drops_near_miss`<br>`map_daos::test_map_query_validation_does_not_require_database`<br>`web/test_web_map_views.py::test_parking_bbox_keeps_inside_crossing_and_edge_areas`, `test_invalid_bbox_shows_the_error_and_sends_no_request`, `test_clearing_the_bbox_shows_everything_again` | [M3](#m3-parking-areas) | Pass | Open: web filter not checked by hand. Phase II API bbox count is 56, as expected |
| 6 | The parking table shows the same filtered records as the map | `web/test_web_map_views.py::test_parking_bbox_keeps_inside_crossing_and_edge_areas` (map IDs = table IDs), `test_every_page_is_loaded_so_no_record_is_lost`<br>`acceptance::test_map_pages_return_exactly_the_bbox_matches[parking]` (all pages = the SQL bbox query) | [M3](#m3-parking-areas) | Pass | Open: table matched the map with no filter (#41 run). Filtered table not checked |
| 7 | The map shows the road segments from the API | `map_daos::test_road_map_returns_intersecting_lines_and_popup_fields`<br>`web/test_web_map_views.py::test_the_real_map_chart_renders` | [M4](#m4-road-segments) | Pass | Pass 2026-12-03 (manual): 4,088 roads. See [Failures and retests](#failures-and-retests) |
| 8 | Selecting a road segment shows its street name and speed limit | `web/test_web_map_views.py::test_selecting_a_road_shows_its_street_name_and_speed_limit`, `test_a_road_without_a_speed_limit_says_not_set` | [M4](#m4-road-segments) | Pass | Open: table shows street name and speed limit (manual). Selection details not checked |
| 9 | The road bbox filter takes coordinates and restricts the results | `acceptance::test_map_pages_return_exactly_the_bbox_matches[roads]` (official data, 183 roads over 8 pages)<br>`acceptance::test_road_bbox_keeps_corner_touch_and_drops_near_miss`<br>`web/test_web_map_views.py::test_road_bbox_keeps_inside_crossing_and_edge_roads`, `test_road_bbox_with_no_matches_shows_a_message` | [M4](#m4-road-segments) | Pass | Open: web filter not checked by hand. Phase II API bbox count is 183, as expected |
| 10 | The road table shows the same filtered records as the map | `web/test_web_map_views.py::test_road_bbox_keeps_inside_crossing_and_edge_roads` (map IDs = table IDs)<br>`acceptance::test_map_pages_return_exactly_the_bbox_matches[roads]` | [M4](#m4-road-segments) | Pass | Open: table matched the map with no filter (#41 run). Filtered table not checked |
| 11 | Latest pings show one ping per vehicle, chosen by the most recent `ts`, with no historical pings | `acceptance::test_latest_pings_show_one_newest_ping_per_vehicle` (official data, compared with a window-function query)<br>`map_daos::test_latest_vehicle_pings_select_before_filtering_and_pagination` (equal timestamps pick the higher `ping_id`, plus null `ts` and empty or missing geometry) | [M5](#m5-latest-pings) | Pass | Pass 2026-12-03 (manual) |
| 12 | Selecting a latest ping shows `vehicle_id` and `plate_number` from `vehicle`, and `ping_id`, `ts` and `speed_kph` from that `location_ping` row | `acceptance::test_latest_ping_fields_come_from_the_ping_and_its_vehicle`<br>`web/test_web_tracking_maps.py::test_latest_pings_use_small_dots_and_match_the_table`<br>`unit/test_tracking_views.py::test_latest_map_and_table_share_rows_and_selection` | [M5](#m5-latest-pings) | Pass | Open: selection details not checked by hand |
| 13 | The bbox filter uses each vehicle's latest location, not its history | `acceptance::test_latest_pings_bbox_ignores_older_pings_inside_the_box` (official data: 7 shown, 23 left out because only older pings are inside)<br>`map_daos::test_latest_vehicle_pings_select_before_filtering_and_pagination` (vehicle −106) | [M6](#m6-latest-pings-bbox) | Pass | Pass 2026-12-03 (manual). API: vehicle 4 has 193 older pings in the box and its latest point is outside it |
| 14 | After filtering, the latest-pings map and table show exactly the same records, one per vehicle, with no older or duplicate pings | `web/test_web_tracking_maps.py::test_latest_pings_use_small_dots_and_match_the_table`<br>`unit/test_tracking_views.py::test_latest_map_and_table_share_rows_and_selection`<br>`acceptance::test_latest_pings_show_one_newest_ping_per_vehicle` (unique `vehicle_id` across pages) | [M5](#m5-latest-pings), [M6](#m6-latest-pings-bbox) | Pass | Pass 2026-12-03 (manual) |
| 15 | Given a vehicle, start and end, the app shows the breadcrumb trail | `acceptance::test_breadcrumb_is_chronological_and_links_each_ping_to_its_own_trips` (inclusive ends, pings out of ID order)<br>`acceptance::test_breadcrumb_across_three_official_trips_matches_the_database`<br>`acceptance::test_breadcrumb_with_no_pings_in_range_is_empty_and_unknown_vehicle_is_404`<br>`map_daos::test_breadcrumb_page_matches_official_ping_and_trip_rows`<br>`unit/test_tracking.py` (ordering across DAO pages, invalid IDs and ranges)<br>`web/test_web_tracking_maps.py::test_breadcrumb_uses_small_dots_and_matches_the_table` | [M7](#m7-breadcrumb) | Pass | Pass 2026-12-03 (manual): vehicle 1, trip 8 |
| 16 | The breadcrumb result shows its `trip_id` | `acceptance::test_breadcrumb_is_chronological_and_links_each_ping_to_its_own_trips` (overlapping trips, a ping in no trip, another vehicle's trip left out)<br>`acceptance::test_breadcrumb_across_three_official_trips_matches_the_database`<br>`unit/test_tracking_views.py::test_breadcrumb_draws_in_api_order_and_reports_all_trip_ids` | [M7](#m7-breadcrumb) | Pass | Pass 2026-12-03 (manual): trip 8. The API returns only trip 8 for that range |
| 17 | A chart shows daily ping counts computed from project data | `acceptance::test_daily_counts_match_utc_day_ranges_and_add_up_to_all_pings`<br>`map_daos::test_daily_ping_counts_match_official_dataset`, `test_daily_ping_counts_api_returns_every_official_date`, `test_daily_ping_counts_page_at_utc_midnight_in_non_utc_session`<br>`unit/test_tracking_views.py::test_daily_chart_uses_api_totals_without_reaggregation`, `test_incomplete_loader_shows_error_instead_of_partial_chart` | [M8](#m8-daily-chart) | Pass | Pass 2026-12-03 (manual) |
| 18 | The frontend is a separate Streamlit project, and all data goes through the REST API | `rules::test_web_application_imports_no_database_driver_orm_or_backend_code`, `test_web_application_contains_no_sql_or_database_settings`, `test_web_application_requirements_have_no_database_driver_orm_or_matplotlib`<br>All `web/` tests run against a fake HTTP layer only | [M9](#m9-separation-and-services) | Pass | Pass 2026-12-03: the live web code matches `main`, which the `rules` tests check |
| 19 | The API follows MVC and handler/DAO in Python, with no ORM | `rules::test_no_orm_or_matplotlib_anywhere_in_the_project`<br>Code layout: `backend/routes` → `backend/handler` → `backend/dao`, and all SQL is in `backend/dao` | [M9](#m9-separation-and-services) | Pass | Pass 2026-12-03: the live API code (`ef6c687`) matches `main` in `backend/` |
| 20 | Existing Phase II endpoints still work. matplotlib and ORMs are not used | `api/` (401 tests, which call all 39 Phase II operations, including current-location 200/204/400/404 and road GeoJSON 200/400/422)<br>`unit/test_handlers.py::test_all_39_operations_are_registered`<br>`rules::test_no_orm_or_matplotlib_anywhere_in_the_project` | Read-only `api/` run against the cloud API | Pass | Pass 2026-12-03 (API): 133 passed, 268 write tests skipped |
| 21 | The database is PostgreSQL 17 with PostGIS and holds the valid Phase I dataset | Docker runs `postgis/postgis:17-3.5` (PostgreSQL 17.5, PostGIS 3.5.2). `python -m ETL validate --schema projectfall2026` passed with 32,752 rows in 11 tables. Also `tests/test_database.py` | [M10](#m10-cloud-database) | Pass | Pass after cleanup: Render reports 4,086 roads and the official road GeoJSON matches the pre-cleanup fingerprint. See [Failures and retests](#failures-and-retests) |
| 22 | The PostgreSQL/PostGIS database is deployed in the cloud and used by the running app | Cloud only | [M10](#m10-cloud-database) | n/a | Pass 2026-12-03 (API): the live API reads the deployed tracking dataset |
| 23 | The REST API is deployed in the cloud and talks to the cloud database | Cloud only | [M9](#m9-separation-and-services) | n/a | Pass 2026-12-03 (API): `/health` is ok and `/docs` lists 47 operations |
| 24 | The Streamlit app is deployed in the cloud and talks to the cloud API | Cloud only | [M9](#m9-separation-and-services) | n/a | Pass 2026-12-03 (manual): every page loaded data from the live API |
| 25 | When asked in a live test, the team makes a database, API or frontend change, redeploys and shows it on the live service | Cloud only | [Oral exam runbook](oral_exam_runbook.md#change-and-redeploy-rehearsal) | n/a | Open: not rehearsed on the cloud yet |

## Local run log

| Date | Commit | Run | Result |
| --- | --- | --- | --- |
| 2026-12-03 | `45358f5` plus the new tests | `tests --ignore=tests/api` on Docker | 264 passed, 0 skipped |
| 2026-12-03 | `45358f5` | `tests/api` with `ALLOW_WRITES=1`, on a local API started with the Docker `DATABASE_URL` | 401 passed, 0 skipped. The server log shows all 39 Phase II operations were called, with no 500s |
| 2026-12-03 | `45358f5` | Row counts after the write tests | Same as the Phase I dataset (30 vehicles, 28,041 pings, 300 trips, 224 parking areas, 4,086 road segments). No `acceptance-*` accounts left |

## Cloud run log

| Date | Frontend URL | API URL | Run | Result |
| --- | --- | --- | --- | --- |
| 2026-12-03 | [TrackStack](https://trackstack-web-i04c.onrender.com/) | [TrackStack API](https://trackstack-api-lh8d.onrender.com/docs) | #41 rollout. Frontend `45358f5`, updated API `ef6c687` | A real project account signed up and logged in through Streamlit. Parking and road maps loaded 224 and 4,088 records with matching tables. Latest pings and a vehicle breadcrumb with trip IDs rendered, and the daily chart loaded 28,041 pings across 62 UTC days. The deployed API passed 133 read-only Phase II tests. |
| 2026-12-03 | [TrackStack](https://trackstack-web-i04c.onrender.com/) | [TrackStack API](https://trackstack-api-lh8d.onrender.com/docs) | Manual checks on the web app by Wilson Morales | All passed: signup, login, wrong-password error, logout, and logged-out redirect to Login from protected URLs. Parking areas: 224, and selecting one shows its ID and capacity. Road segments: 4,088, with a table of street names and speed limits. Latest pings with a bbox filter. Breadcrumb for vehicle 1 from `2025-11-10T02:56:53Z` to `2025-11-10T03:08:05Z`, showing trip 8. Daily ping chart. |
| 2026-12-03 | n/a | [TrackStack API](https://trackstack-api-lh8d.onrender.com/docs) | Read-only API checks from `84507ef`. No writes | `tests/api`: 133 passed, 268 write tests skipped. `/health` is ok, `/docs` lists 47 operations, and the 5 protected GET routes return 401 without a token. Counts match Phase I for vehicles (30), pings (28,041), trips (300), parking areas (224), drivers (12) and assignments (42). Road segments: 4,088 against 4,086. Demo bboxes: 56 parking areas and 183 roads. Vehicle 1 in the trip 8 range: 1 trip and 225 pings. |

The rollout replaced API revision `086e6d5` with `ef6c687`. The public frontend
then completed signup, login and requests to the new map and tracking endpoints.
The [database changelog](database_changelog.md#render-database-rollout-41) records
the backup, restore verification and migration. Road IDs 4087 and 4088 were
already present in Render before the rollout.

## Failures and retests

| Date | Check | What failed | Fix (PR or commit) | Retest date and result |
| --- | --- | --- | --- | --- |
| 2026-12-03 | Row 21, [M4](#m4-road-segments) | Render has 4,088 road segments, but the Phase I dataset has 4,086. The extra rows are IDs 4087 (`NET Road 718E1436`) and 4088 (`NET Road 20833E48`), created on 2026-11-15 and 2026-11-19, both 80 km/h with the same two-point line. All 4,086 Phase I roads match the dataset in name, speed limit and geometry. | Backed up and removed only IDs 4087 and 4088 | Pass: Render reports 4,086, both IDs return 404, and the official road GeoJSON fingerprint is unchanged |

## Manual checks

The expected numbers assume the unmodified Phase I dataset. They are what the local Docker copy returns. If a number differs on the cloud, check the data before you blame the code.

To call protected endpoints from a terminal, log in with a team member's account. Don't create test accounts on the cloud.

```sh
API=https://trackstack-api-lh8d.onrender.com
read -r EMAIL; read -rs PASSWORD
TOKEN=$(curl -s -X POST "$API/api/v1/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
curl -s -H "Authorization: Bearer $TOKEN" "$API/api/v1/maps/parking-areas?limit=1"
```

### M1. Sign up

1. Open the frontend and choose **Sign up**. Enter a team member's real email and a password twice, then select **Create account**.
2. Expect "Account created for …". Sign up again with the same email and expect "An account with that email already exists. Log in instead."
3. Log in with the new account (M2). A successful login shows the row was stored in the cloud database.

This creates one `user_account` row, as the spec requires. It is not tracking data.

### M2. Login gate

1. In a private window, open the frontend URL, then the same URL with `/parking-areas` added. Only **Login** and **Sign up** are available.
2. Log in with a wrong password. Expect "Incorrect email or password." and no protected pages.
3. Log in with the correct password. The sidebar shows **Tracking**, **Maps**, "Logged in as …" and **Logout**.
4. Select **Logout**. Expect "You have been logged out." and the Login page.

### M3. Parking areas

1. Open **Maps › Parking areas**. The caption says "224 parking areas with no bounding box filter, on the map and in the table."
2. Select a polygon. **Selected parking area** shows its ID, name and capacity, matching that ID's table row.
3. Enter `-67.145,18.195,-67.135,18.205` and select **Apply filter**. Expect an orange outline, 56 parking areas, and every shape touching the outline.
4. Compare with `GET /api/v1/maps/parking-areas?bbox=-67.145,18.195,-67.135,18.205&limit=1`. Its `count` should be 56, the same as the table.
5. Enter `1,2,3`. Expect an error and no change to the map.

### M4. Road segments

1. Open **Maps › Road segments**. The caption says "4086 road segments with no bounding box filter, on the map and in the table." This count applies to Docker and Render after cleanup.
2. Select a line. **Selected road segment** shows its street name and speed limit.
3. Apply `-67.145,18.195,-67.135,18.205`. Expect 183 road segments on the map and in the table. `GET /api/v1/maps/road-segments` with the same bbox should return `count` 183.

### M5. Latest pings

1. Open **Tracking › Latest pings**. Expect 30 dots and 30 table rows, each with a different `vehicle_id`.
2. Select a dot. **Selected ping** shows `vehicle_id`, `plate_number`, `ping_id`, `ts` and `speed_kph`.
3. Check the values with the public Phase II routes: `GET /api/v1/location-pings/{ping_id}` gives `ts` and `speed_kph`, and `GET /api/v1/vehicles/{vehicle_id}` gives `plate_number`.

### M6. Latest pings bbox

1. Apply `-67.15,18.18,-67.13,18.21`. Expect 7 vehicles on the map and in the table.
2. Vehicle 4 is not shown. `GET /api/v1/location-pings?vehicle_id=4&bbox=-67.15,18.18,-67.13,18.21&limit=1` returns `count` > 0, so it has older pings inside the box. `GET /api/v1/vehicles/4/current-location` shows that its latest point is outside the box.

### M7. Breadcrumb

1. Open **Tracking › Vehicle breadcrumb**. Enter vehicle `1`, start `2025-11-10T02:56:53Z` and end `2025-11-10T03:08:05Z`, then select **Show trail**.
2. Expect a path with a green start and a red end, "Trip ID: 8", and 225 table rows in time order.
3. Compare with `GET /api/v1/vehicles/1/trips?from_ts=2025-11-10T02:56:53Z&to_ts=2025-11-10T03:08:05Z`, which returns only trip 8. Trip IDs come from the database, so use this response as the reference on the cloud.
4. For several trips, use vehicle `4` from `2025-11-28T11:47:00Z` to `2025-11-28T13:16:00Z`. Expect "Trip IDs: 31, 32, 33".
5. Enter start `2020-01-01T00:00:00Z` and end `2020-01-02T00:00:00Z`. Expect "No pings were recorded in this interval."

### M8. Daily chart

1. Open **Tracking › Daily ping counts**. Expect 62 bars from 2025-10-25 to 2026-02-17.
2. Hover over a bar and compare it with that date in `GET /api/v1/tracking/daily-ping-counts?limit=1000`. The counts add up to 28,041.

### M9. Separation and services

1. `curl "$API/health"` returns `{"status":"ok"}`, and `$API/docs` lists the Phase II and Phase III routes (47 operations).
2. On the cloud host, the Streamlit service has `TRACKSTACK_API_URL` and no `DATABASE_URL`. The API service has `DATABASE_URL` and `TRACKSTACK_SESSION_SECRET`.
3. Open [web_application/requirements.txt](../web_application/requirements.txt). It lists only `streamlit`, `requests` and `pydeck`.
4. Use any page in the cloud frontend and confirm the request appears in the API service's logs.

### M10. Cloud database

1. On the cloud host's database page, confirm PostgreSQL 17 and the service name and host listed in the README.
2. In a read-only session (`SET default_transaction_read_only = on;`), run `SELECT version(), postgis_lib_version();` and confirm the row counts listed under M3 to M8. Use the validation procedure in [VALIDATION.md](../VALIDATION.md).
3. The API's `/health` and any data page in the frontend must work against this database.
