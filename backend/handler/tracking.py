"""Phase III tracking queries using the existing vehicle ping and trip DAOs."""

from collections.abc import Callable, Iterator
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.dao.location_ping import LocationPingDAO
from backend.dao.trip import TripDAO
from backend.handler.map_data import Point
from backend.handler.pagination import Page, PageQuery
from backend.handler.responses import call_dao, require_record, response
from backend.handler.validation import path_id, timestamp

_DAO_PAGE_SIZE = 1000


class BreadcrumbQuery(PageQuery):
    """A required, inclusive time interval for the selected vehicle."""

    from_ts: str = Field(max_length=64, description="Start timestamp with RFC 3339 offset.")
    to_ts: str = Field(max_length=64, description="End timestamp with RFC 3339 offset.")


class BreadcrumbPing(BaseModel):
    """Recorded ping with trip IDs active for that vehicle at the ping timestamp."""

    ping_id: int
    ts: datetime
    geom: Point | None
    speed_kph: float | None
    heading_deg: float | None
    trip_ids: list[int]


class BreadcrumbPage(Page[BreadcrumbPing]):
    """A chronologically ordered page of pings for a single vehicle."""

    vehicle_id: int


class DailyPingCount(BaseModel):
    """The number of recorded pings on one UTC calendar date."""

    date: date
    ping_count: int


def _vehicle_rows(
    fetch: Callable[..., list[dict[str, Any]] | None],
    vehicle_id: int,
    start: datetime,
    end: datetime,
) -> Iterator[dict[str, Any]]:
    offset = 0
    while True:
        rows = require_record(call_dao(
            fetch, vehicle_id, limit=_DAO_PAGE_SIZE, offset=offset, from_ts=start, to_ts=end
        ))
        yield from rows
        if len(rows) < _DAO_PAGE_SIZE:
            return
        offset += len(rows)


class TrackingHandler:
    """Return ordered vehicle trails and daily fleet activity."""

    def daily_ping_counts(self, query: PageQuery) -> Page[DailyPingCount]:
        """Return one page of UTC daily totals and the full number of dates."""
        dao = LocationPingDAO()
        items = call_dao(dao.list_daily_ping_counts, limit=query.limit, offset=query.offset)
        count = call_dao(dao.count_daily_ping_days)
        return Page[DailyPingCount].model_validate({
            "items": items,
            "limit": query.limit,
            "offset": query.offset,
            "count": count,
        })

    def breadcrumb(self, vehicle_id: str, query: BreadcrumbQuery) -> JSONResponse:
        """Validate the interval, sort all matches, and return the requested page."""
        identifier = path_id(vehicle_id, status=400)
        try:
            start, end = timestamp(query.from_ts), timestamp(query.to_ts)
        except (ValueError, OverflowError):
            raise HTTPException(400, "Use RFC 3339 timestamps with a timezone offset.") from None
        if start > end:
            raise HTTPException(400, "from_ts cannot exceed to_ts.")

        # The Phase II DAO pages by ping ID. Sorting once the full interval is
        # loaded avoids placing a chronologically earlier ping on a later page.
        pings = sorted(
            _vehicle_rows(LocationPingDAO().list_vehicle_pings, identifier, start, end),
            key=lambda record: (record["ts"], record["ping_id"]),
        )
        page = pings[query.offset:query.offset + query.limit]
        items = []
        if page:
            trips = list(_vehicle_rows(TripDAO().list_vehicle_trips, identifier, start, end))
            for ping in page:
                trip_ids = sorted(
                    trip["trip_id"] for trip in trips
                    if trip["start_ts"] <= ping["ts"] <= trip["end_ts"]
                )
                items.append({**ping, "trip_ids": trip_ids})
        return response({
            "vehicle_id": identifier,
            "items": items,
            "limit": query.limit,
            "offset": query.offset,
            "count": len(pings),
        })
