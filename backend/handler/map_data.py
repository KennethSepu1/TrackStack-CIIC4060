"""Phase III map queries and paginated responses."""

from collections.abc import Callable
from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.dao._geometry import normalize_bbox
from backend.dao.location_ping import LocationPingDAO
from backend.dao.parking_area import ParkingAreaDAO
from backend.dao.road_segment import RoadSegmentDAO
from backend.handler.responses import call_dao, response
from backend.handler.validation import BIGINT_MAX

T = TypeVar("T")
Position = tuple[float, float]


class PageQuery(BaseModel):
    """Select a bounded page of records in stable order."""

    limit: int = Field(100, ge=1, le=1000, description="Maximum items in this page.")
    offset: int = Field(0, ge=0, le=BIGINT_MAX, description="Number of items to skip.")


class MapQuery(PageQuery):
    """Optionally restrict map records to a WGS84 bounding box."""

    bbox: str | None = Field(
        None, max_length=256, description="minLon,minLat,maxLon,maxLat in WGS84"
    )


class Page(BaseModel, Generic[T]):
    """A page with the total number of matching records before pagination."""

    items: list[T]
    limit: int
    offset: int
    count: int


class Point(BaseModel):
    """GeoJSON point in longitude, latitude order."""

    type: Literal["Point"]
    coordinates: Position


class Polygon(BaseModel):
    """GeoJSON polygon with one or more rings."""

    type: Literal["Polygon"]
    coordinates: list[list[Position]]


class LineString(BaseModel):
    """GeoJSON line in longitude, latitude order."""

    type: Literal["LineString"]
    coordinates: list[Position]


class LatestPing(BaseModel):
    """One vehicle and its globally latest mappable ping."""

    vehicle_id: int
    plate_number: str | None
    ping_id: int
    ts: datetime
    speed_kph: float | None
    geom: Point


class ParkingMapRecord(BaseModel):
    """Parking record and its polygon when the stored geometry is available."""

    parking_area_id: int
    name: str | None
    capacity: int | None
    created_at: datetime | None
    geom: Polygon | None


class RoadMapRecord(BaseModel):
    """Road record and its line when the stored geometry is available."""

    road_id: int
    name: str | None
    speed_limit_kph: int | None
    created_at: datetime | None
    geom: LineString | None


class MapDataHandler:
    """Provide map layers using the existing Phase III DAO operations."""

    def latest_pings(self, query: MapQuery) -> JSONResponse:
        """List at most one ping per vehicle, with bbox applied after selection."""
        dao = LocationPingDAO()
        return self._page(query, dao.list_latest_vehicle_pings, dao.count_latest_vehicle_pings)

    def parking_areas(self, query: MapQuery) -> JSONResponse:
        """List parking areas including their GeoJSON polygons."""
        dao = ParkingAreaDAO()
        return self._page(query, dao.list_parking_areas, dao.count_parking_areas, include_geometry=True)

    def road_segments(self, query: MapQuery) -> JSONResponse:
        """List road segments including their GeoJSON lines."""
        dao = RoadSegmentDAO()
        return self._page(query, dao.list_road_segments, dao.count_road_segments, include_geometry=True)

    @staticmethod
    def _page(
        query: MapQuery,
        fetch: Callable[..., list[dict[str, Any]]],
        count: Callable[..., int],
        **options: Any,
    ) -> JSONResponse:
        bbox = None
        if query.bbox is not None:
            try:
                bbox = normalize_bbox(tuple(map(float, query.bbox.split(","))))
            except (ValueError, OverflowError):
                raise HTTPException(400, "Invalid WGS84 bounding box.") from None
        items = call_dao(fetch, limit=query.limit, offset=query.offset, bbox=bbox, **options)
        total = call_dao(count, bbox=bbox)
        return response({"items": items, "limit": query.limit, "offset": query.offset, "count": total})
