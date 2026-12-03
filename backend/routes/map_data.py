"""Authenticated map data endpoints for Phase III."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from backend.handler.map_data import (
    LatestPing,
    MapDataHandler,
    MapQuery,
    ParkingMapRecord,
    RoadMapRecord,
)
from backend.handler.pagination import Page
from backend.routes.auth import require_session

router = APIRouter(
    prefix="/maps",
    tags=["phase3-maps"],
    dependencies=[Depends(require_session)],
    responses={400: {}, 401: {}},
)


@router.get("/latest-pings", response_model=Page[LatestPing])
def latest_pings(query: Annotated[MapQuery, Query()]) -> JSONResponse:
    """List each vehicle's latest mappable ping in the requested bounding box."""
    return MapDataHandler().latest_pings(query)


@router.get("/parking-areas", response_model=Page[ParkingMapRecord])
def parking_areas(query: Annotated[MapQuery, Query()]) -> JSONResponse:
    """List parking polygons and the fields needed for the map and table."""
    return MapDataHandler().parking_areas(query)


@router.get("/road-segments", response_model=Page[RoadMapRecord])
def road_segments(query: Annotated[MapQuery, Query()]) -> JSONResponse:
    """List road lines and the fields needed for the map and table."""
    return MapDataHandler().road_segments(query)
