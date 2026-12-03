"""Test the bounding box and result helpers shared by the map and tracking pages."""

import math

import pytest

import helpers


def test_valid_bbox_becomes_the_api_value():
    assert helpers.validate_bbox(-67.2, 18.1, -67.05, 18.3) == "-67.2,18.1,-67.05,18.3"


def test_bbox_accepts_the_inclusive_limits():
    assert helpers.validate_bbox(-180, -90, 180, 90) == "-180,-90,180,90"


@pytest.mark.parametrize(
    "bbox, message",
    [
        ((-181, 18, -67, 19), "West must be between -180 and 180."),
        ((-67, 18, 180.5, 19), "East must be between -180 and 180."),
        ((-67, -90.1, -66, 19), "South must be between -90 and 90."),
        ((-67, 18, -66, 91), "North must be between -90 and 90."),
        ((math.nan, 18, -66, 19), "West must be between -180 and 180."),
        ((-67, 18, -66, math.inf), "North must be between -90 and 90."),
    ],
)
def test_bbox_rejects_coordinates_out_of_range(bbox, message):
    with pytest.raises(ValueError, match=message):
        helpers.validate_bbox(*bbox)


@pytest.mark.parametrize(
    "bbox, message",
    [
        ((-66, 18, -67, 19), "West must be less than east."),
        ((-67, 18, -67, 19), "West must be less than east."),
        ((-67, 19, -66, 18), "South must be less than north."),
        ((-67, 18, -66, 18), "South must be less than north."),
    ],
)
def test_bbox_rejects_corners_in_the_wrong_order(bbox, message):
    with pytest.raises(ValueError, match=message):
        helpers.validate_bbox(*bbox)


def test_parse_bbox_reads_text_with_spaces():
    assert helpers.parse_bbox(" -67.2, 18.1 ,-67.05,18.3 ") == "-67.2,18.1,-67.05,18.3"


def test_parse_bbox_treats_blank_text_as_no_filter():
    assert helpers.parse_bbox("   ") is None


@pytest.mark.parametrize(
    "text, message",
    [
        ("-67.2,18.1,-67.05", "Enter four comma-separated numbers"),
        ("-67.2,18.1,-67.05,18.3,0", "Enter four comma-separated numbers"),
        ("west,18.1,-67.05,18.3", "Each bounding box coordinate must be a number."),
        ("-67.2,18.3,-67.05,18.1", "South must be less than north."),
    ],
)
def test_parse_bbox_rejects_bad_text(text, message):
    with pytest.raises(ValueError, match=message):
        helpers.parse_bbox(text)


def test_bbox_params_only_include_a_bbox_when_there_is_one():
    assert helpers.bbox_params(None) == {}
    assert helpers.bbox_params("-67.2,18.1,-67.05,18.3") == {"bbox": "-67.2,18.1,-67.05,18.3"}


def test_read_page_returns_items_and_count():
    body = {"items": [{"road_id": 1}], "limit": 100, "offset": 0, "count": 7}
    assert helpers.read_page(body) == ([{"road_id": 1}], 7)


@pytest.mark.parametrize(
    "body",
    [
        None,
        [{"road_id": 1}],
        {"count": 1},
        {"items": [], "count": "1"},
        {"items": None, "count": 0},
    ],
)
def test_read_page_rejects_bodies_that_are_not_pages(body):
    with pytest.raises(ValueError):
        helpers.read_page(body)


def test_rows_with_geometry_drops_rows_without_geom():
    rows = [
        {"parking_area_id": 1, "geom": {"type": "Polygon", "coordinates": []}},
        {"parking_area_id": 2, "geom": None},
        {"parking_area_id": 3},
    ]
    assert helpers.rows_with_geometry(rows) == [rows[0]]


def test_count_label_uses_singular_and_plural():
    assert helpers.count_label(1, "parking area") == "1 parking area"
    assert helpers.count_label(0, "road segment") == "0 road segments"
    assert helpers.count_label(3, "ping") == "3 pings"
