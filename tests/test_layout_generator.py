import pytest

from api.models.command import Command
from api.models.command_group_type import CommandGroupType
from api.models.command_type import CommandType
from api.models.device import Device
from api.models.device_type import DeviceType
from api.models.layout import MAX_PAGES, Layout
from api.models.remote_button import RemoteButton as B
from api.models.scene import Scene
from hub.layout_generator import PAGE_ROWS, default_device_layout, default_scene_layout


def command(command_id: int, button: B, group: CommandGroupType = CommandGroupType.OTHER) -> Command:
    return Command(
        id=command_id, name=button.value, button=button, type=CommandType.BLUETOOTH,
        command_group=group, bt_action="KEY_X",
    )


def device(device_type: DeviceType, *buttons: B, first_id: int = 1, inputs: int = 0) -> Device:
    commands = [command(first_id + i, button) for i, button in enumerate(buttons)]
    commands += [command(first_id + 100 + i, B.OTHER, CommandGroupType.INPUT) for i in range(inputs)]
    return Device(name=device_type.value, type=device_type, commands=commands)


def player(*buttons: B, **kwargs) -> Device:
    return device(DeviceType.PLAYER, *buttons, **kwargs)


def cells(layout: Layout, page: int = 0) -> dict:
    return {cell.id: cell for cell in layout.pages[page].cells}


def box(cell) -> tuple[int, int, int, int]:
    return cell.x, cell.y, cell.w, cell.h


DIRECTIONS = (B.DIRECTION_UP, B.DIRECTION_DOWN, B.DIRECTION_LEFT, B.DIRECTION_RIGHT, B.SELECT)
DIGITS = (B.NUMBER_ZERO, B.NUMBER_ONE, B.NUMBER_TWO)
COLORS = (B.RED, B.GREEN, B.YELLOW, B.BLUE)


def test_device_without_controls_gets_one_empty_page():
    layout = default_device_layout(device(DeviceType.OTHER))

    assert layout.pages[0].columns == 5
    assert len(layout.pages) == 1
    assert layout.pages[0].cells == [] and layout.pages[0].rows == 1


def test_power_buttons_are_not_part_of_the_layout():
    layout = default_device_layout(device(DeviceType.DISPLAY, B.POWER_TOGGLE, B.POWER_ON, B.POWER_OFF))

    assert layout.pages[0].cells == []


def test_dpad_is_three_by_three_and_only_references_available_directions():
    layout = default_device_layout(player(B.DIRECTION_UP, B.SELECT, first_id=5))

    pad = cells(layout)["dpad"]
    assert box(pad) == (1, 0, 3, 3)
    assert pad.config == {"up": {"command_id": 5}, "select": {"command_id": 6}}


def test_navigation_buttons_use_fixed_dpad_corners():
    layout = default_device_layout(player(*DIRECTIONS, B.BACK, B.HOME, B.MENU, B.EXIT, first_id=10))

    assert cells(layout)["dpad"].config | {} == {
        "up": {"command_id": 10}, "down": {"command_id": 11}, "left": {"command_id": 12},
        "right": {"command_id": 13}, "select": {"command_id": 14},
        "bottom_right": {"command_id": 15}, "bottom_left": {"command_id": 16},
        "top_right": {"command_id": 17}, "top_left": {"command_id": 18},
    }


def test_guide_and_info_take_free_corners_in_order():
    layout = default_device_layout(player(B.DIRECTION_UP, B.BACK, B.GUIDE, B.INFO, first_id=10))

    config = cells(layout)["dpad"].config
    assert config["bottom_right"] == {"command_id": 11}
    assert config["top_left"] == {"command_id": 12}
    assert config["top_right"] == {"command_id": 13}


def test_navigation_buttons_without_a_free_corner_go_to_a_row_below_the_dpad():
    layout = default_device_layout(player(*DIRECTIONS, B.BACK, B.HOME, B.MENU, B.EXIT, B.GUIDE, B.INFO))

    row = [c for c in layout.pages[0].cells if c.type == "button"]
    assert [(c.x, c.y) for c in row] == [(1, 3), (2, 3)]


def test_navigation_buttons_form_a_row_when_there_is_no_dpad():
    layout = default_device_layout(player(B.BACK, B.HOME, B.MENU))

    assert "dpad" not in cells(layout)
    assert [(c.x, c.y) for c in layout.pages[0].cells] == [(1, 0), (2, 0), (3, 0)]


def test_rockers_stay_on_their_side_of_the_dpad_even_when_the_other_is_missing():
    both = default_device_layout(player(*DIRECTIONS, B.VOLUME_UP, B.VOLUME_DOWN, B.MUTE, B.CHANNEL_UP, first_id=1))
    assert box(cells(both)["channel"]) == (0, 0, 1, 3)
    assert box(cells(both)["volume"]) == (4, 0, 1, 3)
    assert cells(both)["volume"].config == {
        "plus": {"command_id": 6}, "minus": {"command_id": 7}, "center": {"command_id": 8},
    }

    channel_only = default_device_layout(player(*DIRECTIONS, B.CHANNEL_UP))
    assert set(cells(channel_only)) == {"dpad", "channel"}

    volume_only = default_device_layout(device(DeviceType.AMPLIFIER, B.VOLUME_UP))
    assert box(cells(volume_only)["volume"]) == (4, 0, 1, 3)


def test_sections_stack_top_to_bottom_without_gaps():
    layout = default_device_layout(player(*DIRECTIONS, B.VOLUME_UP, B.PLAY, B.PAUSE, B.STOP, *COLORS, inputs=1))

    by_id = cells(layout)
    assert [by_id[name].y for name in ("input-101", "dpad", "transport", "colors")] == [0, 1, 4, 5]
    assert layout.pages[0].rows == 6
    assert box(by_id["colors"]) == (0, 5, 5, 1)


def test_transport_wraps_to_more_rows_when_it_has_many_buttons():
    buttons = (B.PREVIOUS_TRACK, B.REWIND, B.PLAY, B.PAUSE, B.STOP, B.FAST_FORWARD, B.NEXT_TRACK)

    layout = default_device_layout(player(*buttons))

    assert box(cells(layout)["transport"]) == (0, 0, 5, 2)


def test_short_transport_is_a_row_of_plain_buttons():
    layout = default_device_layout(player(B.PLAY, B.PAUSE))

    assert [(c.type, c.x) for c in layout.pages[0].cells] == [("button", 1), ("button", 2)]


def test_numpad_is_the_last_block_and_stays_on_the_first_page_when_it_fits():
    layout = default_device_layout(player(*DIRECTIONS, B.PLAY, B.PAUSE, *DIGITS, first_id=1))

    assert len(layout.pages) == 1
    assert layout.pages[0].columns == 5
    numpad = cells(layout)["numpad"]
    assert box(numpad) == (1, 4, 3, 4)
    assert numpad.config == {"digits": {"0": {"command_id": 8}, "1": {"command_id": 9}, "2": {"command_id": 10}}}


def test_numpad_moves_to_the_second_page_when_the_first_is_full():
    layout = default_device_layout(player(*DIRECTIONS, B.PLAY, B.PAUSE, B.STOP, *COLORS, *DIGITS, inputs=5))

    assert len(layout.pages) == 2
    assert {"colors"} <= set(cells(layout, 0)) and "numpad" not in cells(layout, 0)
    assert box(cells(layout, 1)["numpad"]) == (0, 0, 3, 4)
    assert (layout.pages[1].columns, layout.pages[1].rows) == (3, 4)
    assert layout.pages[0].columns == 5


def test_no_digits_means_no_numpad():
    layout = default_device_layout(player(*DIRECTIONS, B.PLAY, B.PAUSE, B.STOP))

    assert "numpad" not in cells(layout)


@pytest.mark.parametrize("count,width,starts", [(1, 2, [1]), (2, 2, [0, 2]), (3, 1, [1, 2, 3]), (5, 1, [0, 1, 2, 3, 4])])
def test_input_buttons_are_one_or_two_columns_wide_depending_on_their_number(count, width, starts):
    layout = default_device_layout(device(DeviceType.DISPLAY, inputs=count))

    inputs = layout.pages[0].cells
    assert [c.w for c in inputs] == [width] * count
    assert [c.x for c in inputs] == starts
    assert {c.y for c in inputs} == {0}


def test_input_buttons_wrap_after_five_columns():
    layout = default_device_layout(device(DeviceType.DISPLAY, inputs=7))

    assert [c.y for c in layout.pages[0].cells] == [0, 0, 0, 0, 0, 1, 1]
    assert [c.x for c in layout.pages[0].cells][5:] == [1, 2]


def test_content_that_does_not_fit_overflows_to_the_next_page_in_whole_blocks():
    layout = default_device_layout(player(*DIRECTIONS, B.PLAY, B.PAUSE, B.STOP, *COLORS, inputs=25))

    assert len(layout.pages) == 2
    assert layout.pages[0].rows == PAGE_ROWS
    assert [c.id for c in layout.pages[0].cells if c.id in ("dpad", "transport")] == ["dpad"]
    assert {"transport", "colors"} <= set(cells(layout, 1))
    assert cells(layout, 1)["transport"].y == 0


def test_the_page_count_is_capped_and_the_layout_stays_valid():
    layout = default_device_layout(player(*DIGITS, inputs=300))

    assert len(layout.pages) == MAX_PAGES


def test_scene_layout_routes_buttons_to_the_right_devices():
    amplifier = device(DeviceType.AMPLIFIER, B.VOLUME_UP, B.VOLUME_DOWN, first_id=10)
    pad = player(*DIRECTIONS, first_id=20)

    layout = default_scene_layout(Scene(name="Movie", devices=[amplifier, pad]))

    by_id = cells(layout)
    assert by_id["volume"].config == {"plus": {"command_id": 10}, "minus": {"command_id": 11}}
    assert by_id["dpad"].config["up"] == {"command_id": 20}


def test_scene_layout_leaves_out_power_and_input_commands():
    pad = player(B.POWER_TOGGLE, B.SELECT, inputs=3)
    display = device(DeviceType.DISPLAY, B.POWER_ON, inputs=3, first_id=50)

    layout = default_scene_layout(Scene(name="Movie", devices=[pad, display]))

    assert list(cells(layout)) == ["dpad"]
    assert layout.pages[0].cells[0].config == {"select": {"command_id": 2}}


def test_scene_without_devices_gets_an_empty_layout():
    assert default_scene_layout(Scene(name="Empty", devices=[])).pages[0].cells == []
