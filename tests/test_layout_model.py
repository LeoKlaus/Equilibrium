import pytest
from pydantic import ValidationError

from api.models.layout import MAX_COLUMNS, MAX_ROWS, Layout


def cell(id="a", x=0, y=0, w=1, h=1, type="button", config=None):
    return {"id": id, "x": x, "y": y, "w": w, "h": h, "type": type, "config": config or {}}


def layout(*cells, columns=6, rows=10, **extra):
    return {"columns": columns, "rows": rows, "cells": list(cells), **extra}


def test_valid_layout_round_trips_unchanged():
    data = layout(
        cell("pad", 0, 0, 3, 3, "dpad", {"up": {"command_id": 1}, "select": {"command_id": 5, "label": "OK"}}),
        cell("vol", 3, 0, 1, 3, "rocker", {"plus": {"command_id": 7}, "minus": {"command_id": 8}}),
        cell("btn", 0, 3, config={"command_id": 21, "icon_id": 4}),
    )

    parsed = Layout.model_validate(data)

    assert parsed.version == 1
    assert [c.id for c in parsed.cells] == ["pad", "vol", "btn"]
    assert parsed.cells[0].config == data["cells"][0]["config"]


def test_empty_layout_is_valid():
    assert Layout.model_validate(layout()).cells == []


@pytest.mark.parametrize("columns,rows", [(0, 5), (5, 0), (MAX_COLUMNS + 1, 5), (5, MAX_ROWS + 1)])
def test_grid_size_limits(columns, rows):
    with pytest.raises(ValidationError):
        Layout.model_validate(layout(columns=columns, rows=rows))


def test_unsupported_version_is_rejected():
    with pytest.raises(ValidationError, match="version"):
        Layout.model_validate(layout(version=2))


@pytest.mark.parametrize("bad", [cell(x=-1), cell(y=-1), cell(w=0), cell(h=0), cell(id="")])
def test_invalid_cell_geometry_is_rejected(bad):
    with pytest.raises(ValidationError):
        Layout.model_validate(layout(bad))


def test_cell_must_fit_inside_the_grid():
    with pytest.raises(ValidationError, match="fit"):
        Layout.model_validate(layout(cell(x=5, w=2), columns=6))
    with pytest.raises(ValidationError, match="fit"):
        Layout.model_validate(layout(cell(y=9, h=2), rows=10))


def test_cell_may_touch_the_grid_edge():
    Layout.model_validate(layout(cell(x=5, y=9), columns=6, rows=10))


def test_duplicate_ids_are_rejected():
    with pytest.raises(ValidationError, match="Duplicate"):
        Layout.model_validate(layout(cell("a", 0, 0), cell("a", 1, 0)))


def test_overlapping_cells_are_rejected():
    with pytest.raises(ValidationError, match="overlap"):
        Layout.model_validate(layout(cell("a", 0, 0, 3, 3, "dpad"), cell("b", 2, 2)))


def test_adjacent_cells_do_not_overlap():
    Layout.model_validate(layout(cell("a", 0, 0, 3, 3, "dpad"), cell("b", 3, 0), cell("c", 0, 3)))


def test_component_minimum_size_is_enforced():
    with pytest.raises(ValidationError, match="at least 3x3"):
        Layout.model_validate(layout(cell(w=2, h=3, type="dpad")))


def test_component_maximum_size_is_enforced():
    with pytest.raises(ValidationError, match="at most"):
        Layout.model_validate(layout(cell(w=3, h=2, type="rocker")))


def test_unknown_component_types_are_kept_with_any_config():
    parsed = Layout.model_validate(layout(cell(type="gauge", w=2, h=2, config={"anything": [1, 2]})))

    assert parsed.cells[0].config == {"anything": [1, 2]}


def test_unknown_component_types_still_need_valid_geometry():
    with pytest.raises(ValidationError, match="overlap"):
        Layout.model_validate(layout(cell("a", type="gauge", w=2, h=2), cell("b", 1, 1)))


def test_unknown_config_keys_on_known_types_are_kept():
    parsed = Layout.model_validate(layout(cell(config={"command_id": 1, "haptic": "heavy"})))

    assert parsed.cells[0].config["haptic"] == "heavy"


def test_config_values_are_type_checked():
    with pytest.raises(ValidationError):
        Layout.model_validate(layout(cell(config={"command_id": "not a number"})))
    with pytest.raises(ValidationError):
        Layout.model_validate(layout(cell("pad", 0, 0, 3, 3, "dpad", {"up": 5})))


def test_numpad_digits_must_be_single_digits():
    ok = {"digits": {str(d): {"command_id": d} for d in range(10)}}
    Layout.model_validate(layout(cell(w=3, h=4, type="numpad", config=ok)))

    with pytest.raises(ValidationError, match="0-9"):
        Layout.model_validate(layout(cell(w=3, h=4, type="numpad", config={"digits": {"10": {}}})))
