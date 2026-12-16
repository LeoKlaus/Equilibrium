import pytest
from pydantic import ValidationError

from api.models.layout import MAX_COLUMNS, MAX_PAGES, MAX_ROWS, Layout


def cell(id="a", x=0, y=0, w=1, h=1, type="button", config=None):
    return {"id": id, "x": x, "y": y, "w": w, "h": h, "type": type, "config": config or {}}


def page(*cells, id="main", columns=6, rows=10):
    return {"id": id, "columns": columns, "rows": rows, "cells": list(cells)}


def layout(*cells, columns=6, rows=10, **extra):
    return {"pages": [page(*cells, columns=columns, rows=rows)], **extra}


def test_valid_layout_round_trips_unchanged():
    data = layout(
        cell("pad", 0, 0, 3, 3, "dpad", {"up": {"command_id": 1}, "select": {"command_id": 5, "label": "OK"}}),
        cell("vol", 3, 0, 1, 3, "rocker", {"plus": {"command_id": 7}, "minus": {"command_id": 8}}),
        cell("btn", 0, 3, config={"command_id": 21, "icon_id": 4}),
    )

    parsed = Layout.model_validate(data)

    assert parsed.version == 1
    cells = parsed.pages[0].cells
    assert [c.id for c in cells] == ["pad", "vol", "btn"]
    assert cells[0].config == data["pages"][0]["cells"][0]["config"]


def test_empty_layout_is_valid():
    assert Layout.model_validate(layout()).pages[0].cells == []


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


def test_transport_cannot_hold_more_buttons_than_its_size():
    buttons = [{"command_id": i} for i in range(7)]
    Layout.model_validate(layout(cell(w=4, h=2, type="transport", config={"buttons": buttons})))

    with pytest.raises(ValidationError, match="at most 6 buttons"):
        Layout.model_validate(layout(cell(w=3, h=2, type="transport", config={"buttons": buttons})))


def test_rocker_center_needs_room_for_a_third_row():
    config = {"plus": {"command_id": 1}, "minus": {"command_id": 2}, "center": {"command_id": 3}}
    Layout.model_validate(layout(cell(w=1, h=3, type="rocker", config=config)))

    with pytest.raises(ValidationError, match="height of at least 3"):
        Layout.model_validate(layout(cell(w=1, h=2, type="rocker", config=config)))


def test_unknown_component_types_are_kept_with_any_config():
    parsed = Layout.model_validate(layout(cell(type="gauge", w=2, h=2, config={"anything": [1, 2]})))

    assert parsed.pages[0].cells[0].config == {"anything": [1, 2]}


def test_unknown_component_types_still_need_valid_geometry():
    with pytest.raises(ValidationError, match="overlap"):
        Layout.model_validate(layout(cell("a", type="gauge", w=2, h=2), cell("b", 1, 1)))


def test_unknown_config_keys_on_known_types_are_kept():
    parsed = Layout.model_validate(layout(cell(config={"command_id": 1, "haptic": "heavy"})))

    assert parsed.pages[0].cells[0].config["haptic"] == "heavy"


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


def test_dpad_accepts_corner_slots():
    config = {"up": {"command_id": 1}, "top_left": {"command_id": 2}, "bottom_right": {"command_id": 3}}

    Layout.model_validate(layout(cell(w=3, h=3, type="dpad", config=config)))


def test_the_same_coordinates_can_be_used_on_different_pages():
    data = {"pages": [page(cell("a"), id="one"), page(cell("b"), id="two")]}

    assert len(Layout.model_validate(data).pages) == 2


def test_ids_must_be_unique_across_pages():
    with pytest.raises(ValidationError, match="Duplicate cell"):
        Layout.model_validate({"pages": [page(cell("a"), id="one"), page(cell("a"), id="two")]})
    with pytest.raises(ValidationError, match="Duplicate page"):
        Layout.model_validate({"pages": [page(id="one"), page(id="one")]})


def test_each_page_has_its_own_row_count():
    data = {"pages": [page(cell("a", y=3), id="one", rows=4), page(cell("b", y=3), id="two", rows=2)]}

    with pytest.raises(ValidationError, match="fit"):
        Layout.model_validate(data)


def test_page_count_is_limited():
    pages = [page(id=str(i)) for i in range(MAX_PAGES + 1)]

    with pytest.raises(ValidationError):
        Layout.model_validate({"pages": pages})
    with pytest.raises(ValidationError):
        Layout.model_validate({"pages": []})


def test_each_page_has_its_own_column_count():
    wide = page(cell("a", x=4), id="wide", columns=5)
    narrow = page(cell("b", x=2), id="narrow", columns=3)

    Layout.model_validate({"pages": [wide, narrow]})
    with pytest.raises(ValidationError, match="fit"):
        Layout.model_validate({"pages": [wide, page(cell("c", x=3), id="narrow", columns=3)]})
