"""Check that the tracking maps draw small fixed-size dots and match their tables."""

import json
from types import SimpleNamespace

import pytest

st = pytest.importorskip("streamlit")
pytest.importorskip("pydeck")
from streamlit.testing.v1 import AppTest  # noqa: E402

PING_COLUMNS = ["vehicle_id", "plate_number", "ping_id", "ts", "speed_kph"]


def start_page(name, rows):
    """Return an AppTest for one tracking page whose loader returns rows."""
    app = AppTest.from_string(
        f"import streamlit as st\n"
        f"import tracking_views\n"
        f"tracking_views.{name}(lambda path, params: st.session_state['rows'])\n",
        default_timeout=15,
    )
    app.session_state["rows"] = rows
    return app


def capture_maps(monkeypatch, select=None):
    """Record every deck sent to st.pydeck_chart; optionally select one marker."""
    decks = []

    def fake_chart(deck, **_options):
        decks.append(deck)
        objects = {}
        if select is not None:
            layer = deck.layers[0]
            objects = {layer.id: [layer.data[select]]}
        return SimpleNamespace(selection=SimpleNamespace(objects=objects))

    monkeypatch.setattr(st, "pydeck_chart", fake_chart)
    return decks


def assert_small_fixed_dots(deck):
    """Every marker layer must use the same small radius in pixels at any zoom."""
    layers = [layer for layer in json.loads(deck.to_json())["layers"]
              if layer["@@type"] == "ScatterplotLayer"]
    assert layers
    for layer in layers:
        assert layer["radiusMinPixels"] == layer["radiusMaxPixels"] <= 8
        assert "radiusUnits" not in layer
        if layer.get("stroked"):
            assert layer["lineWidthMinPixels"] == layer["lineWidthMaxPixels"]


def latest_ping(index, geom=True):
    return {
        "vehicle_id": index, "plate_number": f"TEST-{index}", "ping_id": 100 + index,
        "ts": "2026-03-01T14:00:00Z", "speed_kph": 30.5,
        "geom": {"type": "Point", "coordinates": [-67 + 0.01 * index, 18]} if geom else None,
    }


def test_latest_pings_use_small_dots_and_match_the_table(monkeypatch):
    rows = [latest_ping(1), latest_ping(2, geom=False), latest_ping(3)]
    decks = capture_maps(monkeypatch, select=1)
    app = start_page("render_latest_pings", rows).run()
    assert not app.exception
    assert_small_fixed_dots(decks[0])

    # The map and the table hold exactly the same pings (the one without coordinates is in neither).
    map_ids = [marker["ping_id"] for marker in decks[0].layers[0].data]
    table = app.dataframe[-1].value
    assert map_ids == table["ping_id"].tolist() == [101, 103]

    # Selecting a marker shows that ping with the five ping columns.
    assert app.subheader[0].value == "Selected ping"
    assert list(app.dataframe[0].proto.column_order) == PING_COLUMNS
    selected = app.dataframe[0].value
    assert selected["ping_id"].tolist() == [103]
    assert selected["plate_number"].tolist() == ["TEST-3"]


def test_breadcrumb_uses_small_dots_and_matches_the_table(monkeypatch):
    rows = [
        {"ping_id": 1, "ts": "2026-03-01T14:00:00Z", "speed_kph": 20, "trip_ids": [5],
         "geom": {"type": "Point", "coordinates": [-67, 18]}},
        {"ping_id": 2, "ts": "2026-03-01T14:01:00Z", "speed_kph": 21, "trip_ids": [5],
         "geom": None},
        {"ping_id": 3, "ts": "2026-03-01T14:02:00Z", "speed_kph": 22, "trip_ids": [5],
         "geom": {"type": "Point", "coordinates": [-67.01, 18.01]}},
    ]
    decks = capture_maps(monkeypatch)
    app = start_page("render_breadcrumb", rows).run()
    for widget, value in zip(app.text_input, ("7", "2026-03-01T14:00:00Z", "2026-03-01T15:00:00Z")):
        widget.set_value(value)
    app.button[0].click().run()
    assert not app.exception
    assert_small_fixed_dots(decks[0])

    # The path and the table both skip the ping without coordinates.
    assert decks[0].layers[0].data[0]["path"] == [[-67, 18], [-67.01, 18.01]]
    assert app.dataframe[0].value["ping_id"].tolist() == [1, 3]


def test_breadcrumb_without_coordinates_shows_no_map_and_no_table(monkeypatch):
    rows = [{"ping_id": 1, "ts": "2026-03-01T14:00:00Z", "speed_kph": 20, "trip_ids": [],
             "geom": None}]
    decks = capture_maps(monkeypatch)
    app = start_page("render_breadcrumb", rows).run()
    for widget, value in zip(app.text_input, ("7", "2026-03-01T14:00:00Z", "2026-03-01T15:00:00Z")):
        widget.set_value(value)
    app.button[0].click().run()
    assert not app.exception
    assert decks == []
    assert not app.dataframe
    assert app.info[0].value == "The pings in this interval have no map coordinates."
