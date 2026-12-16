from api.models.command import Command
from api.models.command_group_type import CommandGroupType
from api.models.command_type import CommandType
from api.models.device import Device
from api.models.device_type import DeviceType
from api.models.remote_button import RemoteButton
from hub.button_assignment import assign_buttons


def make_device(device_type: DeviceType, first_id: int, *buttons: RemoteButton) -> Device:
    commands = [
        Command(
            id=first_id + index,
            name=button.value,
            button=button,
            type=CommandType.BLUETOOTH,
            command_group=CommandGroupType.OTHER,
            bt_action="KEY_X",
        )
        for index, button in enumerate(buttons)
    ]
    return Device(name=device_type.value, type=device_type, commands=commands)


def assigned_ids(devices: list[Device]) -> dict[RemoteButton, int | None]:
    return {button: command.id for button, command in assign_buttons(devices).items()}


def test_no_devices_assigns_nothing():
    assert assign_buttons([]) == {}


def test_amplifier_handles_volume_and_player_handles_the_rest():
    amplifier = make_device(DeviceType.AMPLIFIER, 10, RemoteButton.VOLUME_UP, RemoteButton.MUTE)
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.PLAY, RemoteButton.SELECT)

    assert assigned_ids([amplifier, player]) == {
        RemoteButton.VOLUME_UP: 10,
        RemoteButton.MUTE: 11,
        RemoteButton.PLAY: 20,
        RemoteButton.SELECT: 21,
    }


def test_amplifier_volume_wins_over_player_volume():
    amplifier = make_device(DeviceType.AMPLIFIER, 10, RemoteButton.VOLUME_UP)
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.VOLUME_UP, RemoteButton.VOLUME_DOWN)

    assert assigned_ids([player, amplifier]) == {RemoteButton.VOLUME_UP: 10}


def test_player_provides_volume_without_amplifier():
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.VOLUME_UP)

    assert assigned_ids([player]) == {RemoteButton.VOLUME_UP: 20}


def test_display_provides_volume_when_nothing_else_can():
    amplifier = make_device(DeviceType.AMPLIFIER, 10, RemoteButton.PLAY)
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.SELECT)
    display = make_device(DeviceType.DISPLAY, 30, RemoteButton.VOLUME_UP, RemoteButton.MUTE)

    assert assigned_ids([amplifier, player, display]) == {
        RemoteButton.SELECT: 20,
        RemoteButton.VOLUME_UP: 30,
        RemoteButton.MUTE: 31,
    }


def test_volume_is_not_split_between_devices():
    amplifier = make_device(DeviceType.AMPLIFIER, 10, RemoteButton.MUTE)
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.VOLUME_UP)

    assert assigned_ids([amplifier, player]) == {RemoteButton.MUTE: 10}


def test_transport_and_home_belong_to_the_player():
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.NEXT_TRACK, RemoteButton.PREVIOUS_TRACK, RemoteButton.HOME)

    assert assigned_ids([player]) == {
        RemoteButton.NEXT_TRACK: 20,
        RemoteButton.PREVIOUS_TRACK: 21,
        RemoteButton.HOME: 22,
    }


def test_power_buttons_are_never_assigned():
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.POWER_TOGGLE, RemoteButton.POWER_ON)

    assert assign_buttons([player]) == {}


def test_display_is_used_when_there_is_no_player():
    display = make_device(DeviceType.DISPLAY, 30, RemoteButton.MENU)

    assert assigned_ids([display]) == {RemoteButton.MENU: 30}


def test_player_is_preferred_over_display():
    display = make_device(DeviceType.DISPLAY, 30, RemoteButton.MENU)
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.EXIT)

    assert assigned_ids([display, player]) == {RemoteButton.EXIT: 20}


def test_only_the_first_device_of_a_type_is_used():
    first = make_device(DeviceType.PLAYER, 20, RemoteButton.PLAY)
    second = make_device(DeviceType.PLAYER, 40, RemoteButton.PAUSE)

    assert assigned_ids([first, second]) == {RemoteButton.PLAY: 20}


def test_first_command_wins_for_duplicate_buttons():
    player = make_device(DeviceType.PLAYER, 20, RemoteButton.PLAY, RemoteButton.PLAY)

    assert assigned_ids([player]) == {RemoteButton.PLAY: 20}


def test_buttons_outside_a_devices_role_are_not_assigned():
    amplifier = make_device(DeviceType.AMPLIFIER, 10, RemoteButton.PLAY)
    other = make_device(DeviceType.OTHER, 50, RemoteButton.PAUSE)

    assert assign_buttons([amplifier, other]) == {}
