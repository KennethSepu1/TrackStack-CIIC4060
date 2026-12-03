"""Test the parking area and road segment pages against a fake API (no server or database)."""

import json
from types import SimpleNamespace

import pytest

st = pytest.importorskip("streamlit")
pytest.importorskip("pydeck")
pytest.importorskip("requests")
from streamlit.testing.v1 import AppTest  # noqa: E402

import api_client  # noqa: E402
import map_views  # noqa: E402
from fake_api import FakeResponse  # noqa: E402

# The filter box used below: west, south, east, north.
BOX = "-67.2,18.1,-67.1,18.2"
FAR_AWAY_BOX = "-66.0,17.0,-65.9,17.1"


def square(west, south, east, north):
    """Return a GeoJSON Polygon for a rectangle."""
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {"type": "Polygon", "coordinates": [ring]}


def line(start, end):
    """Return a GeoJSON LineString between two points."""
    return {"type": "LineString", "coordinates": [list(start), list(end)]}


PARKING = [
    {"parking_area_id": 1, "name": "Inside", "capacity": 10, "geom": square(-67.15, 18.15, -67.14, 18.16)},
    {"parking_area_id": 2, "name": "Outside", "capacity": 20, "geom": square(-67.05, 18.15, -67.04, 18.16)},
    {"parking_area_id": 3, "name": "Crosses the west edge", "capacity": 30,
     "geom": square(-67.21, 18.15, -67.19, 18.16)},
    {"parking_area_id": 4, "name": "Touches the east edge", "capacity": 40,
     "geom": square(-67.10, 18.15, -67.09, 18.16)},
    {"parking_area_id": 5, "name": "No shape", "capacity": 50, "geom": None},
]

ROADS = [
    {"road_id": 7, "name": "Calle Inside", "speed_limit_kph": 25, "geom": line((-67.16, 18.15), (-67.15, 18.16))},
    {"road_id": 8, "name": "Calle Outside", "speed_limit_kph": 35, "geom": line((-67.05, 18.15), (-67.04, 18.16))},
    {"road_id": 9, "name": "PR-2", "speed_limit_kph": 45, "geom": line((-67.25, 18.15), (-67.15, 18.15))},
    {"road_id": 10, "name": "Ends on the south edge", "speed_limit_kph": None,
     "geom": line((-67.15, 18.05), (-67.15, 18.10))},
]


def touches_box(geom, bbox):
    """Return True when the shape's corners overlap the box, edges included.

    For the rectangles and straight lines above this gives the same answer as
    the API's ST_Intersects.
    """
    if geom is None:
        return False
    west, south, east, north = [float(part) for part in bbox.split(",")]
    points = geom["coordinates"][0] if geom["type"] == "Polygon" else geom["coordinates"]
    lons = [point[0] for point in points]
    lats = [point[1] for point in points]
    return min(lons) <= east and max(lons) >= west and min(lats) <= north and max(lats) >= south


def serve(records):
    """Answer like the map endpoints: keep the records that touch the bbox, then return one page."""

    def answer(params):
        bbox = params.get("bbox")
        matches = [record for record in records if bbox is None or touches_box(record["geom"], bbox)]
        offset, limit = params["offset"], params["limit"]
        body = {"items": matches[offset:offset + limit], "limit": limit, "offset": offset, "count": len(matches)}
        return FakeResponse(200, body)

    return answer


def start_page(name):
    """Return an AppTest that renders one map page with the real API client and a saved token."""
    app = AppTest.from_string(
        f"import api_client\nimport map_views\nmap_views.{name}(api_client.load_items)\n",
        default_timeout=15,
    )
    app.session_state["access_token"] = "token-for-ana"
    return app


def capture_maps(monkeypatch, id_field=None, clicked_id=None):
    """Replace st.pydeck_chart: record every deck, and pretend the user clicked one record."""
    decks = []

    def fake_chart(deck, **_options):
        decks.append(deck)
        layer = deck.layers[0]
        clicked = [row for row in layer.data if id_field and row[id_field] == clicked_id]
        return SimpleNamespace(selection=SimpleNamespace(objects={layer.id: clicked}))

    monkeypatch.setattr(st, "pydeck_chart", fake_chart)
    return decks


def apply_bbox(app, text):
    """Type a bbox in the form and submit it."""
    app.text_input[0].set_value(text)
    app.button[0].click().run()


def map_ids(deck, id_field):
    """Return the IDs drawn by the deck's data layer."""
    return [row[id_field] for row in deck.layers[0].data]


def table_ids(app, id_field):
    """Return the IDs in the page's table."""
    return app.dataframe[-1].value[id_field].tolist()


def metrics(app):
    """Return the selection details as {label: value}."""
    return {metric.label: metric.value for metric in app.metric}


# Parking areas: bbox cases


def test_parking_without_a_bbox_shows_every_area_with_a_shape(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))
    decks = capture_maps(monkeypatch)
    app = start_page("render_parking_areas").run()
    assert not app.exception
    assert "bbox" not in fake_api.calls[0]["params"]
    assert map_ids(decks[-1], "parking_area_id") == table_ids(app, "parking_area_id") == [1, 2, 3, 4]
    assert [caption.value for caption in app.caption][:2] == [
        "4 parking areas with no bounding box filter, on the map and in the table.",
        "Left out because they have no stored map shape: 1 parking area.",
    ]


def test_parking_bbox_keeps_inside_crossing_and_edge_areas(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))
    decks = capture_maps(monkeypatch)
    app = start_page("render_parking_areas").run()
    apply_bbox(app, " -67.2, 18.1, -67.1, 18.2 ")
    assert not app.exception
    assert fake_api.calls[-1]["params"]["bbox"] == BOX
    # 1 is inside, 3 crosses the west edge, 4 touches the east edge; 2 is outside.
    assert map_ids(decks[-1], "parking_area_id") == table_ids(app, "parking_area_id") == [1, 3, 4]
    # The box itself is drawn as an outline on top of the parking areas.
    assert [layer.id for layer in decks[-1].layers] == ["parking-areas", "bbox-outline"]


def test_parking_bbox_with_no_matches_shows_a_message(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))
    decks = capture_maps(monkeypatch)
    app = start_page("render_parking_areas").run()
    apply_bbox(app, FAR_AWAY_BOX)
    assert not app.exception
    assert app.info[0].value.startswith("No parking areas intersect this bounding box.")
    assert not app.dataframe
    assert len(decks) == 1  # only the map from before the filter


def test_clearing_the_bbox_shows_everything_again(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))
    capture_maps(monkeypatch)
    app = start_page("render_parking_areas").run()
    apply_bbox(app, BOX)
    apply_bbox(app, "")
    assert "bbox" not in fake_api.calls[-1]["params"]
    assert table_ids(app, "parking_area_id") == [1, 2, 3, 4]


@pytest.mark.parametrize(
    "text, message",
    [
        ("-67.2,18.1,-67.1", "Enter four comma-separated numbers: west, south, east, north."),
        ("west,18.1,-67.1,18.2", "Each bounding box coordinate must be a number."),
        ("-67.1,18.1,-67.2,18.2", "West must be less than east."),
        ("-67.2,18.1,-67.1,91", "North must be between -90 and 90."),
    ],
)
def test_invalid_bbox_shows_the_error_and_sends_no_request(fake_api, monkeypatch, text, message):
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))
    capture_maps(monkeypatch)
    app = start_page("render_parking_areas").run()
    calls_before = len(fake_api.calls)
    apply_bbox(app, text)
    assert not app.exception
    assert app.error[0].value == message
    assert len(fake_api.calls) == calls_before
    assert not app.dataframe


def test_every_page_is_loaded_so_no_record_is_lost(fake_api, monkeypatch):
    monkeypatch.setattr(api_client, "PAGE_SIZE", 2)
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))
    decks = capture_maps(monkeypatch)
    app = start_page("render_parking_areas").run()
    assert not app.exception
    assert [call["params"]["offset"] for call in fake_api.calls] == [0, 2, 4]
    assert map_ids(decks[-1], "parking_area_id") == table_ids(app, "parking_area_id") == [1, 2, 3, 4]


# Parking areas: selection and errors


def test_selecting_a_parking_area_shows_its_id_and_capacity(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))
    capture_maps(monkeypatch, id_field="parking_area_id", clicked_id=3)
    app = start_page("render_parking_areas").run()
    assert not app.exception
    assert app.subheader[0].value == "Selected parking area"
    assert metrics(app) == {"Parking area ID": "3", "Name": "Crosses the west edge", "Capacity": "30"}


def test_a_click_left_from_an_older_filter_shows_no_details(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/parking-areas", serve(PARKING))

    def chart_still_reporting_area_2(deck, **_options):
        # The browser can still report a click on area 2 after the filter removed it.
        return SimpleNamespace(selection=SimpleNamespace(objects={"parking-areas": [PARKING[1]]}))

    monkeypatch.setattr(st, "pydeck_chart", chart_still_reporting_area_2)
    app = start_page("render_parking_areas").run()
    assert metrics(app)["Parking area ID"] == "2"
    apply_bbox(app, BOX)
    assert not app.exception
    assert not app.subheader
    assert not app.metric


def test_api_error_shows_a_message_and_no_map(fake_api, monkeypatch):
    fake_api.add("GET", "/maps/parking-areas", 500, {"detail": "Database operation failed."})
    decks = capture_maps(monkeypatch)
    app = start_page("render_parking_areas").run()
    assert not app.exception
    assert app.error[0].value == "Could not load data from the API: Database operation failed."
    assert decks == []
    assert not app.dataframe


# Road segments


def test_road_bbox_keeps_inside_crossing_and_edge_roads(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/road-segments", serve(ROADS))
    decks = capture_maps(monkeypatch)
    app = start_page("render_road_segments").run()
    assert map_ids(decks[-1], "road_id") == table_ids(app, "road_id") == [7, 8, 9, 10]
    apply_bbox(app, BOX)
    assert not app.exception
    assert fake_api.calls[-1]["params"]["bbox"] == BOX
    # 7 is inside, 9 crosses the west edge, 10 ends on the south edge; 8 is outside.
    assert map_ids(decks[-1], "road_id") == table_ids(app, "road_id") == [7, 9, 10]


def test_road_bbox_with_no_matches_shows_a_message(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/road-segments", serve(ROADS))
    capture_maps(monkeypatch)
    app = start_page("render_road_segments").run()
    apply_bbox(app, FAR_AWAY_BOX)
    assert app.info[0].value.startswith("No road segments intersect this bounding box.")
    assert not app.dataframe


def test_selecting_a_road_shows_its_street_name_and_speed_limit(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/road-segments", serve(ROADS))
    capture_maps(monkeypatch, id_field="road_id", clicked_id=9)
    app = start_page("render_road_segments").run()
    assert not app.exception
    assert app.subheader[0].value == "Selected road segment"
    assert metrics(app) == {"Road ID": "9", "Street name": "PR-2", "Speed limit": "45 km/h"}


def test_a_road_without_a_speed_limit_says_not_set(fake_api, monkeypatch):
    fake_api.add_answer("GET", "/maps/road-segments", serve(ROADS))
    capture_maps(monkeypatch, id_field="road_id", clicked_id=10)
    app = start_page("render_road_segments").run()
    assert metrics(app)["Speed limit"] == "Not set"


# Drawing


@pytest.mark.parametrize(
    "name, path, records",
    [("render_parking_areas", "/maps/parking-areas", PARKING), ("render_road_segments", "/maps/road-segments", ROADS)],
)
def test_the_real_map_chart_renders(fake_api, name, path, records):
    fake_api.add_answer("GET", path, serve(records))
    app = start_page(name).run()
    assert not app.exception
    assert len(app.get("deck_gl_json_chart")) == 1


def test_line_widths_are_fixed_in_screen_pixels():
    parking = json.loads(map_views.parking_layer(PARKING[:1]).to_json())
    road = json.loads(map_views.road_layer(ROADS[:1]).to_json())
    outline = json.loads(map_views.bbox_outline_layer(BOX).to_json())
    assert parking["lineWidthMinPixels"] == parking["lineWidthMaxPixels"]
    assert outline["lineWidthMinPixels"] == outline["lineWidthMaxPixels"]
    assert road["widthMinPixels"] == road["widthMaxPixels"]
    # No "pixels" unit strings, which pydeck would turn into broken expressions.
    assert "pixels" not in json.dumps([parking, road, outline]).replace("Pixels", "")
