"""Authenticated tracking endpoints for the Streamlit interface."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from backend.handler.pagination import Page, PageQuery
from backend.handler.tracking import (
    BreadcrumbPage,
    BreadcrumbQuery,
    DailyPingCount,
    TrackingHandler,
)
from backend.routes.auth import require_session

router = APIRouter(
    prefix="/tracking",
    tags=["phase3-tracking"],
    dependencies=[Depends(require_session)],
    responses={400: {}, 401: {}},
)


@router.get("/daily-ping-counts")
def daily_ping_counts(query: Annotated[PageQuery, Query()]) -> Page[DailyPingCount]:
    """List recorded ping counts by UTC date, oldest first."""
    return TrackingHandler().daily_ping_counts(query)


@router.get("/vehicles/{vehicle_id}/breadcrumb", response_model=BreadcrumbPage, responses={404: {}})
def breadcrumb(vehicle_id: str, query: Annotated[BreadcrumbQuery, Query()]) -> JSONResponse:
    """List a vehicle's pings in chronological order with matching trip IDs."""
    return TrackingHandler().breadcrumb(vehicle_id, query)
