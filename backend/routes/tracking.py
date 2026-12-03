"""Authenticated breadcrumb data endpoint for the Streamlit interface."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from backend.handler.tracking import BreadcrumbPage, BreadcrumbQuery, TrackingHandler
from backend.routes.auth import require_session

router = APIRouter(
    prefix="/tracking",
    tags=["phase3-tracking"],
    dependencies=[Depends(require_session)],
    responses={400: {}, 401: {}, 404: {}},
)


@router.get("/vehicles/{vehicle_id}/breadcrumb", response_model=BreadcrumbPage)
def breadcrumb(vehicle_id: str, query: Annotated[BreadcrumbQuery, Query()]) -> JSONResponse:
    """List a vehicle's pings in chronological order with matching trip IDs."""
    return TrackingHandler().breadcrumb(vehicle_id, query)
