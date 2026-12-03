"""Test the tracking widgets with a stand-in for the authenticated page loader."""

from types import SimpleNamespace

import pytest

st = pytest.importorskip("streamlit")
pytest.importorskip("pydeck")
from streamlit.testing.v1 import AppTest


def page(name, rows):
    app = AppTest.from_string(f"""
import streamlit as st
from web_application.tracking_views import {name}

def load_items(path, params):
    st.session_state['last_call'] = (path, dict(params))
    return st.session_state['rows']

{name}(load_items)
""", default_timeout=15)
    app.session_state["rows"] = rows
    return app


def test_latest_map_and_table_share_rows_and_selection(monkeypatch):
    points = [
        {"vehicle_id": index, "plate_number": f"TEST-{index}", "ping_id": 10 + index,
         "ts": "2026-03-01T14:00:00Z", "speed_kph": 20,
         "geom": {"type": "Point", "coordinates": [-67 + 0.01 * index, 18]}}
        for index in (1, 2)
    ]
    marker_batches = []

    def select(deck, **_options):
        layer = deck.layers[0]
        marker_batches.append(layer.data)
        return SimpleNamespace(selection=SimpleNamespace(objects={layer.id: [layer.data[1]]}))

    monkeypatch.setattr(st, "pydeck_chart", select)
    app = page("render_latest_pings", points).run()
    assert not app.exception
    assert app.session_state["last_call"] == ("/maps/latest-pings", {})
    assert app.dataframe[0].value["ping_id"].tolist() == [12]
    assert app.dataframe[1].value["ping_id"].tolist() == [row["ping_id"] for row in marker_batches[0]]

    app.text_input[0].set_value("-67.2,18.1,-67.05,18.3")
    app.button[0].click().run()
    assert app.session_state["last_call"] == ("/maps/latest-pings", {"bbox": "-67.2,18.1,-67.05,18.3"})
    app.text_input[0].set_value("invalid")
    app.button[0].click().run()
    assert app.error[0].value == "Enter four comma-separated coordinates."


def test_breadcrumb_draws_in_api_order_and_reports_all_trip_ids(monkeypatch):
    points = [
        {"ping_id": 30, "ts": "2026-03-01T14:00:00Z", "speed_kph": 20, "trip_ids": [15],
         "geom": {"type": "Point", "coordinates": [-67, 18]}},
        {"ping_id": 25, "ts": "2026-03-01T14:01:00Z", "speed_kph": 22, "trip_ids": [12, 15],
         "geom": {"type": "Point", "coordinates": [-67.01, 18.01]}},
    ]
    maps = []
    monkeypatch.setattr(st, "pydeck_chart", lambda deck, **_: maps.append(deck))
    app = page("render_breadcrumb", points).run()
    assert not app.exception
    for widget, value in zip(app.text_input, ("7", "2026-03-01T14:00:00Z", "2026-03-01T15:00:00Z"), strict=True):
        widget.set_value(value)
    app.button[0].click().run()
    assert not app.exception
    assert app.session_state["last_call"] == (
        "/tracking/vehicles/7/breadcrumb",
        {"from_ts": "2026-03-01T14:00:00+00:00", "to_ts": "2026-03-01T15:00:00+00:00"},
    )
    assert maps[0].layers[0].data[0]["path"] == [row["geom"]["coordinates"] for row in points]
    assert app.dataframe[0].value["ping_id"].tolist() == [30, 25]
    assert app.markdown[0].value == "Trip IDs: 12, 15"


def test_daily_chart_uses_api_totals_without_reaggregation(monkeypatch):
    rows = [{"date": "2026-03-01", "ping_count": 23}, {"date": "2026-03-02", "ping_count": 45}]
    plotted = []
    monkeypatch.setattr(st, "bar_chart", lambda data, **kwargs: plotted.append((data, kwargs)))
    app = page("render_daily_ping_counts", rows).run()
    assert not app.exception
    assert app.session_state["last_call"] == ("/tracking/daily-ping-counts", {})
    assert plotted == [(rows, {"x": "date", "y": "ping_count", "x_label": "Day (UTC)", "y_label": "Pings"})]


def test_latest_map_renders_with_streamlit_chart():
    row = {
        "vehicle_id": 3, "plate_number": "TEST-3", "ping_id": 42,
        "ts": "2026-03-01T14:00:00Z", "speed_kph": None,
        "geom": {"type": "Point", "coordinates": [-67, 18]},
    }
    app = page("render_latest_pings", [row]).run()
    assert not app.exception
    assert len(app.get("deck_gl_json_chart")) == 1
    assert app.dataframe[0].value["ping_id"].tolist() == [42]


def test_incomplete_loader_shows_error_instead_of_partial_chart():
    app = AppTest.from_string("""
from web_application.tracking_views import render_daily_ping_counts

def load_items(path, params):
    raise RuntimeError('incomplete page')

render_daily_ping_counts(load_items)
""").run()
    assert not app.exception
    assert app.error[0].value == "The tracking data could not be loaded. Try again."
    assert not app.get("arrow_vega_lite_chart")
