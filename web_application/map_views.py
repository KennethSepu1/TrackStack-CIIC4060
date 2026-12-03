"""Parking area and road segment pages: a bbox filter, an interactive map and a matching table (#39)."""

from collections.abc import Callable, Mapping
from typing import Any

import pydeck as pdk
import streamlit as st

import helpers

PageLoader = Callable[[str, Mapping[str, str]], list[dict[str, Any]]]

PARKING_LAYER = "parking-areas"
ROAD_LAYER = "road-segments"
PARKING_COLUMNS = ("parking_area_id", "name", "capacity")
PARKING_LABELS = {"parking_area_id": "ID", "name": "Name", "capacity": "Capacity"}
ROAD_COLUMNS = ("road_id", "name", "speed_limit_kph")
ROAD_LABELS = {"road_id": "Road ID", "name": "Street name", "speed_limit_kph": "Speed limit (km/h)"}
BLUE = [30, 91, 183]
ORANGE = [230, 120, 20]
# Line widths in screen pixels. Using the same min and max keeps a width fixed at
# every zoom. (width_units="pixels" would not work: pydeck sends plain strings
# to deck.gl as expressions, the same problem the tracking markers had.)
OUTLINE_PIXELS = 2
ROAD_PIXELS = 4


def bbox_form(state_key: str) -> str | None:
    """Show the bbox form and return the active filter; stop the page if the input is invalid."""
    saved = st.session_state.get(state_key)
    with st.form(f"{state_key}_form"):
        text = st.text_input(
            "Bounding box (west, south, east, north)",
            value=saved or "",
            key=f"{state_key}_input",
            placeholder="-67.16,18.19,-67.13,18.22",
            help="Longitude and latitude in degrees. Leave blank to show everything.",
        )
        submitted = st.form_submit_button("Apply filter")
    if submitted:
        try:
            st.session_state[state_key] = helpers.parse_bbox(text)
        except ValueError as error:
            st.error(str(error))
            st.stop()
    return st.session_state.get(state_key)


def load_rows(load_items: PageLoader, path: str, bbox: str | None) -> list[dict[str, Any]]:
    """Fetch every matching row (all pages) from the API; show the error and stop if that fails."""
    try:
        return load_items(path, helpers.bbox_params(bbox))
    except (LookupError, RuntimeError) as error:
        st.error(f"Could not load data from the API: {error}")
        st.stop()


def show_empty_message(plural_noun: str, bbox: str | None) -> None:
    """Explain that there is nothing to draw, and how to get results."""
    if bbox:
        st.info(f"No {plural_noun} intersect this bounding box. Try a larger box, or clear it to show all.")
    else:
        st.info(f"No {plural_noun} with a map shape were found.")


def show_summary(noun: str, shown: int, received: int, bbox: str | None) -> None:
    """Say how many records the map and table show, and how many had no shape to draw."""
    if bbox:
        where = f"intersecting the box {bbox}"
    else:
        where = "with no bounding box filter"
    st.caption(f"{helpers.count_label(shown, noun)} {where}, on the map and in the table.")
    missing = received - shown
    if missing:
        st.caption(f"Left out because they have no stored map shape: {helpers.count_label(missing, noun)}.")


def bbox_outline_layer(bbox: str) -> pdk.Layer:
    """Draw the filter box as an orange outline, so it is clear which shapes it touches."""
    west, south, east, north = [float(part) for part in bbox.split(",")]
    corners = [[west, south], [east, south], [east, north], [west, north]]
    return pdk.Layer(
        "PolygonLayer",
        id="bbox-outline",
        data=[{"polygon": corners}],
        get_polygon="polygon",
        filled=False,
        get_line_color=ORANGE,
        line_width_min_pixels=OUTLINE_PIXELS,
        line_width_max_pixels=OUTLINE_PIXELS,
    )


def make_deck(layers: list[pdk.Layer], points: list[list[float]], tooltip: dict) -> pdk.Deck:
    """Build the map, centered and zoomed so that every point is visible."""
    view = pdk.data_utils.compute_view(points)
    return pdk.Deck(layers=layers, initial_view_state=view, map_style="light", tooltip=tooltip)


def find_selected(selection: Any, layer_id: str, id_field: str, rows: list[dict]) -> dict | None:
    """Return the row the user clicked on the map, or None when nothing is selected."""
    clicked = selection.selection.objects.get(layer_id, [])
    if not clicked:
        return None
    # Look the ID up in the rows on screen, so the details come from the same
    # list as the table, and a click left over from an older filter shows nothing.
    clicked_id = clicked[0].get(id_field)
    for row in rows:
        if row[id_field] == clicked_id:
            return row
    return None


# Parking areas


def parking_layer(areas: list[dict]) -> pdk.Layer:
    """Draw each parking area's polygon, filled and clickable."""
    return pdk.Layer(
        "PolygonLayer",
        id=PARKING_LAYER,
        data=areas,
        get_polygon="geom.coordinates",
        get_fill_color=[30, 91, 183, 90],
        get_line_color=BLUE,
        line_width_min_pixels=OUTLINE_PIXELS,
        line_width_max_pixels=OUTLINE_PIXELS,
        pickable=True,
        auto_highlight=True,
    )


def parking_points(areas: list[dict]) -> list[list[float]]:
    """Return the corners of every parking area's outer ring, used to fit the map."""
    points = []
    for area in areas:
        points.extend(area["geom"]["coordinates"][0])
    return points


def show_selected_parking_area(area: dict) -> None:
    """Show the clicked parking area's ID and capacity, with its name."""
    st.subheader("Selected parking area")
    id_column, name_column, capacity_column = st.columns(3)
    id_column.metric("Parking area ID", area["parking_area_id"])
    name_column.metric("Name", area["name"])
    capacity_column.metric("Capacity", area["capacity"])


def render_parking_areas(load_items: PageLoader) -> None:
    """Parking areas page: bbox form, polygon map, the clicked area's details and a matching table."""
    st.title("Parking areas")
    bbox = bbox_form("parking_bbox")
    rows = load_rows(load_items, "/maps/parking-areas", bbox)
    # The map and the table both use this one list, so they always show the same IDs.
    areas = helpers.rows_with_geometry(rows)
    if not areas:
        show_empty_message("parking areas", bbox)
        return
    show_summary("parking area", len(areas), len(rows), bbox)

    layers = [parking_layer(areas)]
    if bbox is not None:
        layers.append(bbox_outline_layer(bbox))
    tooltip = {"text": "Parking area {parking_area_id}\nCapacity: {capacity}"}
    st.caption("Click a parking area on the map to see its ID and capacity.")
    selection = st.pydeck_chart(
        make_deck(layers, parking_points(areas), tooltip),
        key="parking_map", on_select="rerun", selection_mode="single-object",
    )
    area = find_selected(selection, PARKING_LAYER, "parking_area_id", areas)
    if area is not None:
        show_selected_parking_area(area)
    st.dataframe(areas, column_order=PARKING_COLUMNS, column_config=PARKING_LABELS, hide_index=True)


# Road segments


def road_layer(roads: list[dict]) -> pdk.Layer:
    """Draw each road segment's line, clickable."""
    return pdk.Layer(
        "PathLayer",
        id=ROAD_LAYER,
        data=roads,
        get_path="geom.coordinates",
        get_color=BLUE,
        width_min_pixels=ROAD_PIXELS,
        width_max_pixels=ROAD_PIXELS,
        pickable=True,
        auto_highlight=True,
    )


def road_points(roads: list[dict]) -> list[list[float]]:
    """Return every point of every road segment's line, used to fit the map."""
    points = []
    for road in roads:
        points.extend(road["geom"]["coordinates"])
    return points


def speed_text(speed_limit_kph: int | None) -> str:
    """Format a speed limit such as "45 km/h", or "Not set" when there is none."""
    if speed_limit_kph is None:
        return "Not set"
    return f"{speed_limit_kph} km/h"


def show_selected_road(road: dict) -> None:
    """Show the clicked road segment's street name and speed limit, with its ID."""
    st.subheader("Selected road segment")
    id_column, name_column, speed_column = st.columns(3)
    id_column.metric("Road ID", road["road_id"])
    name_column.metric("Street name", road["name"])
    speed_column.metric("Speed limit", speed_text(road["speed_limit_kph"]))


def render_road_segments(load_items: PageLoader) -> None:
    """Road segments page: bbox form, line map, the clicked road's details and a matching table."""
    st.title("Road segments")
    bbox = bbox_form("road_bbox")
    rows = load_rows(load_items, "/maps/road-segments", bbox)
    # The map and the table both use this one list, so they always show the same IDs.
    roads = helpers.rows_with_geometry(rows)
    if not roads:
        show_empty_message("road segments", bbox)
        return
    show_summary("road segment", len(roads), len(rows), bbox)

    layers = [road_layer(roads)]
    if bbox is not None:
        layers.append(bbox_outline_layer(bbox))
    tooltip = {"text": "{name}\nSpeed limit: {speed_limit_kph} km/h"}
    st.caption("Click a road segment on the map to see its street name and speed limit.")
    selection = st.pydeck_chart(
        make_deck(layers, road_points(roads), tooltip),
        key="road_map", on_select="rerun", selection_mode="single-object",
    )
    road = find_selected(selection, ROAD_LAYER, "road_id", roads)
    if road is not None:
        show_selected_road(road)
    st.dataframe(roads, column_order=ROAD_COLUMNS, column_config=ROAD_LABELS, hide_index=True)
