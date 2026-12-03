"""Reusable checks for bounding boxes and API result pages, shared by the map and tracking pages."""

from typing import Any


def _check_range(name: str, value: float, limit: float) -> None:
    """Raise ValueError unless value is between -limit and limit."""
    # NaN fails every comparison, so this check also rejects it.
    if not -limit <= value <= limit:
        raise ValueError(f"{name} must be between {-limit} and {limit}.")


def validate_bbox(west: float, south: float, east: float, north: float) -> str:
    """Check a bounding box and return it as the API's bbox value "west,south,east,north"."""
    _check_range("West", west, 180)
    _check_range("East", east, 180)
    _check_range("South", south, 90)
    _check_range("North", north, 90)
    if west >= east:
        raise ValueError("West must be less than east.")
    if south >= north:
        raise ValueError("South must be less than north.")
    return f"{west},{south},{east},{north}"


def parse_bbox(text: str) -> str | None:
    """Turn "west,south,east,north" text into a bbox value, or None when the text is blank."""
    if not text.strip():
        return None
    parts = text.split(",")
    if len(parts) != 4:
        raise ValueError("Enter four comma-separated numbers: west, south, east, north.")
    try:
        west, south, east, north = [float(part) for part in parts]
    except ValueError:
        raise ValueError("Each bounding box coordinate must be a number.") from None
    return validate_bbox(west, south, east, north)


def bbox_params(bbox: str | None) -> dict[str, str]:
    """Return the query parameters for an optional bbox filter."""
    if bbox is None:
        return {}
    return {"bbox": bbox}


def read_page(body: Any) -> tuple[list[dict], int]:
    """Check that a response body is one page of results and return its items and total count."""
    if not isinstance(body, dict):
        raise ValueError("The API response is not a page of results.")
    items = body.get("items")
    count = body.get("count")
    if not isinstance(items, list) or not isinstance(count, int):
        raise ValueError("The API response is missing its items or count.")
    return items, count


def rows_with_geometry(rows: list[dict]) -> list[dict]:
    """Keep the rows that have a geometry, so a map and its table show the same rows."""
    return [row for row in rows if row.get("geom") is not None]


def count_label(count: int, noun: str) -> str:
    """Describe a result count, for example "1 parking area" or "3 parking areas"."""
    if count == 1:
        return f"1 {noun}"
    return f"{count} {noun}s"
