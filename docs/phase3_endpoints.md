# Phase III API

All paths below are under `/api/v1`. The [Phase II endpoints](phase2_endpoints.md) keep their existing contracts and access rules. The API's `/docs` describes the new operations.

## Authentication

| Method and path | Request | Success | Common errors |
| --- | --- | --- | --- |
| `POST /auth/signup` | `{ "email": "student@example.org", "password": "example password" }` | `201` with `user_id` and normalized `email` | `400` for invalid input, `409` for duplicate email |
| `POST /auth/login` | Same fields as signup | `200` with `access_token`, `token_type`, `expires_at`, and `user` (`user_id`, `email`) | `400` for invalid JSON/body fields, `401` for incorrect credentials |
| `GET /auth/session` | `Authorization: Bearer <access_token>` | `200` with `user_id` and `email` | `401` for a missing, invalid, or expired token |

Set `TRACKSTACK_SESSION_SECRET` on the API service to a randomly generated secret of at least 32 bytes. Use the same value across API instances and use HTTPS in deployment. Login and session verification return `503` if the key is missing or too short. Keep the key on the API service.

Store the token in the individual Streamlit session, verify it with `GET /auth/session` before displaying protected pages, and send it with requests to the Phase III data endpoints. Clear the session's token and any protected data when the user signs out or when the API returns `401`. Logout discards the token from the client. The signed token expires one hour after issuance.

## Map data

| Method and path | Items | Stable order |
| --- | --- | --- |
| `GET /maps/latest-pings` | `vehicle_id`, `plate_number`, `ping_id`, `ts`, `speed_kph`, `geom` (Point) | `vehicle_id` ascending |
| `GET /maps/parking-areas` | `parking_area_id`, `name`, `capacity`, `created_at`, `geom` (Polygon) | `parking_area_id` ascending |
| `GET /maps/road-segments` | `road_id`, `name`, `speed_limit_kph`, `created_at`, `geom` (LineString) | `road_id` ascending |

Send the bearer token and optionally `bbox=minLon,minLat,maxLon,maxLat`. Use longitudes from -180 to 180 and latitudes from -90 to 90, with each minimum strictly smaller than its maximum. Boundaries are inclusive. A polygon or line qualifies when it intersects the box. Latest pings are selected by `ts` and then `ping_id` descending before the bbox check. A vehicle whose latest ping is missing a mappable point or lies outside the box is omitted.

Responses have `items`, `limit` (1–1000, default 100), `offset` (default 0), and `count` (whole filtered result). Advance the offset by the number of received items until it reaches `count`. Empty results return `200` with empty `items`. Invalid filters or pagination return `400`. `401` indicates a missing or invalid session. The unfiltered spatial lists may contain `geom: null`. Use the same collection of mappable rows for both the map and table.

## Vehicle breadcrumb

`GET /tracking/vehicles/{vehicle_id}/breadcrumb?from_ts=2026-03-01T12:00:00Z&to_ts=2026-03-01T13:00:00Z` requires a bearer token. Both timestamps require an RFC 3339 offset and the interval includes both ends. The usual `limit`, `offset`, and `count` pagination fields apply. The response includes `vehicle_id` and `items` ordered by `ts` and then `ping_id`, both ascending. Each item contains `ping_id`, `ts`, `geom`, `speed_kph`, `heading_deg`, and `trip_ids`.

A ping belongs to every trip for the same vehicle whose start/end interval contains its timestamp. A ping can return zero or several matching IDs. Collect the IDs across all fetched pages to display the trip IDs for the full trail. A known vehicle with no pings returns `200` with empty items. Invalid identifiers or intervals return `400`. Unknown vehicles return `404`. This endpoint uses the existing Phase II vehicle DAO reads and sorts the complete interval before returning a page.

## Daily ping counts

`GET /tracking/daily-ping-counts?limit=2&offset=0` requires a bearer token. Each item contains a UTC date (`YYYY-MM-DD`) and the number of recorded pings on that date. Dates appear oldest first. Pings without a timestamp and dates with no recorded pings are omitted.

This example shows the first two dates in a seven-day result.

```json
{
  "items": [
    {"date": "2026-03-01", "ping_count": 120},
    {"date": "2026-03-02", "ping_count": 97}
  ],
  "limit": 2,
  "offset": 0,
  "count": 7
}
```

`limit` defaults to 100 and accepts 1–1000. `offset` defaults to 0 and must be nonnegative. `count` is the total number of dates. Advance the offset by the number of returned items until it reaches `count`. An empty page returns `200` with `items: []`. Invalid pagination returns `400`, and a missing or invalid session returns `401`.

## Tracking page integration

Register `render_latest_pings`, `render_breadcrumb`, and `render_daily_ping_counts` from `web_application/tracking_views.py` behind the Streamlit application's shared session gate. Pass each renderer a loader taking a path relative to `/api/v1` and a mapping of query parameters. The shared HTTP client should send the bearer token and return the combined `items` across every page. Route an expired session back to sign-in, raise `LookupError` for an unknown vehicle, and raise `RuntimeError` on a failed or incomplete page. The tracking pages were tested with Streamlit 1.67 and PyDeck 0.9.3.
