from dataclasses import dataclass
from math import ceil

from api.models.command import Command
from api.models.command_group_type import CommandGroupType
from api.models.device import Device
from api.models.layout import MAX_PAGES, Layout
from api.models.remote_button import RemoteButton
from api.models.scene import Scene
from hub.button_assignment import assign_buttons, first_commands_by_button

B = RemoteButton

COLUMNS = 5
PAGE_ROWS = 8
DPAD_SIZE = 3
DPAD_X = (COLUMNS - DPAD_SIZE) // 2
NUMPAD_WIDTH = 3
NUMPAD_HEIGHT = 4
WIDE_INPUTS_UP_TO = 2

CORNER_BUTTONS = {B.EXIT: "top_left", B.MENU: "top_right", B.HOME: "bottom_left", B.BACK: "bottom_right"}
CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")
SPARE_CORNER_BUTTONS = (B.GUIDE, B.INFO)
NAVIGATION_BUTTONS = (B.BACK, B.HOME, B.MENU, B.EXIT, B.GUIDE, B.INFO)
TRANSPORT_BUTTONS = (
    B.PREVIOUS_TRACK, B.REWIND, B.PLAY, B.PAUSE, B.PLAYPAUSE, B.STOP, B.FAST_FORWARD, B.NEXT_TRACK, B.RECORD,
)
DIGITS = (
    B.NUMBER_ZERO, B.NUMBER_ONE, B.NUMBER_TWO, B.NUMBER_THREE, B.NUMBER_FOUR,
    B.NUMBER_FIVE, B.NUMBER_SIX, B.NUMBER_SEVEN, B.NUMBER_EIGHT, B.NUMBER_NINE,
)


def default_device_layout(device: Device) -> Layout:
    inputs = [command for command in device.commands if command.command_group == CommandGroupType.INPUT]
    return _build(first_commands_by_button(device), inputs)


def default_scene_layout(scene: Scene) -> Layout:
    return _build(assign_buttons(scene.devices), [])


@dataclass
class _Unit:
    height: int
    cells: list[dict]


def _cell(cell_id: str, type: str, x: int, y: int, w: int, h: int, config: dict) -> dict:
    return {"id": cell_id, "type": type, "x": x, "y": y, "w": w, "h": h, "config": config}


def _slot(command: Command) -> dict:
    return {"command_id": command.id}


def _named(slots: dict[str, Command | None]) -> dict[str, dict]:
    return {name: _slot(command) for name, command in slots.items() if command is not None}


def _button_row(items: list[tuple[str, str, dict]]) -> _Unit:
    start = (COLUMNS - len(items)) // 2
    return _Unit(1, [_cell(cell_id, type, start + offset, 0, 1, 1, config) for offset, (cell_id, type, config) in enumerate(items)])


def _command_items(commands: list[Command]) -> list[tuple[str, str, dict]]:
    return [(f"button-{command.id}", "button", _slot(command)) for command in commands]


def _input_units(inputs: list[Command]) -> list[_Unit]:
    width = 2 if len(inputs) <= WIDE_INPUTS_UP_TO else 1
    per_row = COLUMNS // width
    units = []
    for start in range(0, len(inputs), per_row):
        row = inputs[start:start + per_row]
        x = (COLUMNS - len(row) * width) // 2
        units.append(_Unit(1, [
            _cell(f"input-{command.id}", "button", x + offset * width, 0, width, 1, _slot(command))
            for offset, command in enumerate(row)
        ]))
    return units


def _pad_units(buttons: dict[RemoteButton, Command]) -> list[_Unit]:
    directions: dict[str, Command | None] = {
        "up": buttons.get(B.DIRECTION_UP), "down": buttons.get(B.DIRECTION_DOWN),
        "left": buttons.get(B.DIRECTION_LEFT), "right": buttons.get(B.DIRECTION_RIGHT),
        "select": buttons.get(B.SELECT),
    }
    rockers = {
        "channel": (0, {"plus": buttons.get(B.CHANNEL_UP), "minus": buttons.get(B.CHANNEL_DOWN)}),
        "volume": (COLUMNS - 1, {"plus": buttons.get(B.VOLUME_UP), "minus": buttons.get(B.VOLUME_DOWN), "center": buttons.get(B.MUTE)}),
    }

    navigation = {button: buttons[button] for button in NAVIGATION_BUTTONS if button in buttons}
    cells = []

    if any(directions.values()):
        corners: dict[str, Command | None] = {}
        for button, corner in CORNER_BUTTONS.items():
            if button in navigation:
                corners[corner] = navigation.pop(button)
        free_corners = [corner for corner in CORNERS if corner not in corners]
        for button in SPARE_CORNER_BUTTONS:
            if button in navigation and free_corners:
                corners[free_corners.pop(0)] = navigation.pop(button)
        cells.append(_cell("dpad", "dpad", DPAD_X, 0, DPAD_SIZE, DPAD_SIZE, _named({**directions, **corners})))

    for name, (x, slots) in rockers.items():
        if any(slots.values()):
            cells.append(_cell(name, "rocker", x, 0, 1, DPAD_SIZE, _named(slots)))

    units = [_Unit(DPAD_SIZE, cells)] if cells else []
    remaining = list(navigation.values())
    for start in range(0, len(remaining), COLUMNS):
        units.append(_button_row(_command_items(remaining[start:start + COLUMNS])))
    return units


def _bottom_units(buttons: dict[RemoteButton, Command]) -> list[_Unit]:
    units = []

    transport = [buttons[button] for button in TRANSPORT_BUTTONS if button in buttons]
    if len(transport) >= 3:
        height = ceil(len(transport) / COLUMNS)
        config = {"buttons": [_slot(command) for command in transport]}
        units.append(_Unit(height, [_cell("transport", "transport", 0, 0, COLUMNS, height, config)]))
    elif transport:
        units.append(_button_row(_command_items(transport)))

    colors = {"red": buttons.get(B.RED), "green": buttons.get(B.GREEN), "yellow": buttons.get(B.YELLOW), "blue": buttons.get(B.BLUE)}
    if any(colors.values()):
        units.append(_Unit(1, [_cell("colors", "colors", 0, 0, COLUMNS, 1, _named(colors))]))

    digits = {str(index): buttons.get(button) for index, button in enumerate(DIGITS)}
    if any(digits.values()):
        x = (COLUMNS - NUMPAD_WIDTH) // 2
        units.append(_Unit(NUMPAD_HEIGHT, [_cell("numpad", "numpad", x, 0, NUMPAD_WIDTH, NUMPAD_HEIGHT, {"digits": _named(digits)})]))

    return units


def _paginate(units: list[_Unit]) -> list[dict]:
    pages: list[tuple[list[dict], int]] = []
    cells: list[dict] = []
    used = 0
    for unit in units:
        if cells and used + unit.height > PAGE_ROWS:
            pages.append((cells, used))
            cells, used = [], 0
        cells += [{**cell, "y": cell["y"] + used} for cell in unit.cells]
        used += unit.height
    pages.append((cells, max(used, 1)))

    return [_page(number, page_cells, rows) for number, (page_cells, rows) in enumerate(pages[:MAX_PAGES], start=1)]


def _page(number: int, cells: list[dict], rows: int) -> dict:
    """A page of its own for the number pad only needs the pad's width."""
    if len(cells) == 1 and cells[0]["type"] == "numpad":
        return {"id": f"page-{number}", "columns": NUMPAD_WIDTH, "rows": rows, "cells": [{**cells[0], "x": 0}]}
    return {"id": f"page-{number}", "columns": COLUMNS, "rows": rows, "cells": cells}


def _build(buttons: dict[RemoteButton, Command], inputs: list[Command]) -> Layout:
    units = _input_units(inputs) + _pad_units(buttons) + _bottom_units(buttons)
    return Layout.model_validate({"pages": _paginate(units)})
