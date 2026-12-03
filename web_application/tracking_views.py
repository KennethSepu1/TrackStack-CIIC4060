"""Streamlit tracking pages for the authenticated application navigation."""

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

import pydeck as pdk
import streamlit as st

PageLoader = Callable[[str, Mapping[str, str]], list[dict[str, Any]]]
_PING_COLUMNS = ("vehicle_id", "plate_number", "ping_id", "ts", "speed_kph")
_LATEST_LAYER = "trackstack-latest-pings"
# Marker radius in screen pixels. Using the same min and max pixel radius keeps
# every dot this size at any zoom. (radius_units="pixels" does not work here:
# pydeck sends plain strings as expressions, so deck.gl never sees "pixels".)
_DOT_PIXELS = 5


def _load(loader: PageLoader, path: str, params: Mapping[str, str]) -> list[dict[str, Any]]:
    try:
        with st.spinner("Loading tracking data…"):
            return loader(path, params)
    except LookupError:
        st.warning("Vehicle not found.")
    except RuntimeError:
        st.error("The tracking data could not be loaded. Try again.")
    st.stop()


def _bbox(value: str) -> str:
    if not value.strip():
        return ""
    try:
        west, south, east, north = map(float, value.split(","))
    except ValueError:
        raise ValueError("Enter four comma-separated coordinates.") from None
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Use valid coordinates with west < east and south < north.")
    return f"{west},{south},{east},{north}"


def _position(row: dict[str, Any]) -> list[float] | None:
    geometry = row.get("geom")
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        return None
    coordinate = geometry.get("coordinates")
    if not isinstance(coordinate, list) or len(coordinate) != 2:
        return None
    return coordinate


def _deck(layers: list[pdk.Layer], positions: list[list[float]]) -> pdk.Deck:
    if len(positions) == 1:
        lon, lat = positions[0]
        view = pdk.ViewState(longitude=lon, latitude=lat, zoom=14)
    else:
        view = pdk.data_utils.compute_view(positions)
    return pdk.Deck(layers=layers, initial_view_state=view, map_style="light")


def render_latest_pings(load_items: PageLoader) -> None:
    """Render the latest-ping map and table after the shared session gate."""
    st.title("Latest vehicle pings")
    active_bbox = st.session_state.get("tracking_latest_bbox", "")
    with st.form("tracking_latest_bbox_form"):
        bbox_input = st.text_input(
            "Bounding box (west, south, east, north)",
            value=active_bbox,
            key="tracking_latest_bbox_input",
            placeholder="-67.20,18.15,-67.05,18.30",
            help="Leave blank to show the whole fleet.",
        )
        submitted = st.form_submit_button("Apply filter")
    if submitted:
        try:
            active_bbox = _bbox(bbox_input)
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state["tracking_latest_bbox"] = active_bbox

    params = {"bbox": active_bbox} if active_bbox else {}
    rows = _load(load_items, "/maps/latest-pings", params)
    markers = []
    for row in rows:
        if (position := _position(row)) is not None:
            markers.append({**{key: row[key] for key in _PING_COLUMNS}, "position": position})
    if not markers:
        st.info("No latest pings match this area.")
        return

    layer = pdk.Layer(
        "ScatterplotLayer",
        id=_LATEST_LAYER,
        data=markers,
        get_position="position",
        radius_min_pixels=_DOT_PIXELS,
        radius_max_pixels=_DOT_PIXELS,
        get_fill_color=[30, 91, 183],
        get_line_color=[255, 255, 255],
        stroked=True,
        # Fixed outline width too, so it does not grow when zoomed in.
        line_width_min_pixels=2,
        line_width_max_pixels=2,
        pickable=True,
    )
    selection = st.pydeck_chart(
        _deck([layer], [item["position"] for item in markers]),
        key="tracking_latest_map", on_select="rerun", selection_mode="single-object",
    )
    selected = selection.selection.objects.get(_LATEST_LAYER, [])
    if selected:
        ping_id = selected[0]["ping_id"]
        current = next((row for row in markers if row["ping_id"] == ping_id), None)
        if current is not None:
            st.subheader("Selected ping")
            st.dataframe([current], column_order=_PING_COLUMNS, hide_index=True)
    st.dataframe(markers, column_order=_PING_COLUMNS, hide_index=True)


def _interval(start: str, end: str) -> dict[str, str]:
    try:
        start_time, end_time = datetime.fromisoformat(start), datetime.fromisoformat(end)
    except ValueError:
        raise ValueError("Use timestamps such as 2026-03-01T14:00:00Z.") from None
    if start_time.utcoffset() is None or end_time.utcoffset() is None:
        raise ValueError("Include the timezone offset in both timestamps.")
    if start_time > end_time:
        raise ValueError("Start must be before or equal to end.")
    return {"from_ts": start_time.isoformat(), "to_ts": end_time.isoformat()}


def render_breadcrumb(load_items: PageLoader) -> None:
    """Render one vehicle's chronological trail and the associated trip IDs."""
    st.title("Vehicle breadcrumb")
    with st.form("tracking_breadcrumb_form"):
        vehicle_id = st.text_input("Vehicle ID")
        start = st.text_input("Start timestamp", placeholder="2026-03-01T14:00:00Z")
        end = st.text_input("End timestamp", placeholder="2026-03-01T16:00:00Z")
        submitted = st.form_submit_button("Show trail")
    if submitted:
        vehicle_id = vehicle_id.strip()
        if not vehicle_id.isascii() or not vehicle_id.isdecimal() or len(vehicle_id) > 19:
            st.error("Enter a valid positive vehicle ID.")
            return
        if not 1 <= int(vehicle_id) < 2**63:
            st.error("Enter a valid positive vehicle ID.")
            return
        try:
            interval = _interval(start, end)
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state["tracking_breadcrumb_query"] = (vehicle_id, interval)

    query = st.session_state.get("tracking_breadcrumb_query")
    if query is None:
        return
    identifier, interval = query
    rows = _load(load_items, f"/tracking/vehicles/{identifier}/breadcrumb", interval)
    if not rows:
        st.info("No pings were recorded in this interval.")
        return

    trip_ids = sorted({trip_id for row in rows for trip_id in row["trip_ids"]})
    if not trip_ids:
        st.write("No recorded trip matches these pings.")
    else:
        label = "Trip ID" if len(trip_ids) == 1 else "Trip IDs"
        st.write(f"{label}: {', '.join(map(str, trip_ids))}")

    # The map and the table show the same pings: the ones that have coordinates.
    mapped = [row for row in rows if _position(row) is not None]
    if not mapped:
        st.info("The pings in this interval have no map coordinates.")
        return
    positions = [_position(row) for row in mapped]
    layers = []
    endpoints = [{"position": positions[0], "color": [34, 144, 100]}]
    if len(positions) > 1:
        endpoints.append({"position": positions[-1], "color": [205, 66, 66]})
        layers.append(
            pdk.Layer(
                "PathLayer",
                id="trackstack-breadcrumb-path",
                data=[{"path": positions}],
                get_path="path",
                get_color=[30, 91, 183],
                width_min_pixels=3,
            )
        )
    layers.append(
        pdk.Layer(
            "ScatterplotLayer",
            id="trackstack-breadcrumb-endpoints",
            data=endpoints,
            get_position="position",
            radius_min_pixels=_DOT_PIXELS,
            radius_max_pixels=_DOT_PIXELS,
            get_fill_color="color",
        )
    )
    st.pydeck_chart(_deck(layers, positions), key="tracking_breadcrumb_map")
    st.dataframe(mapped, column_order=("ping_id", "ts", "speed_kph", "trip_ids"), hide_index=True)


def render_daily_ping_counts(load_items: PageLoader) -> None:
    """Display the API's UTC daily ping totals, including every returned page."""
    st.title("Daily ping counts")
    rows = _load(load_items, "/tracking/daily-ping-counts", {})
    if not rows:
        st.info("No daily ping counts are available.")
        return
    st.bar_chart(rows, x="date", y="ping_count", x_label="Day (UTC)", y_label="Pings")
