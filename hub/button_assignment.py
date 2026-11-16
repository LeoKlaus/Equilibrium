from collections.abc import Iterable

from api.models.command import Command
from api.models.device import Device
from api.models.device_type import DeviceType
from api.models.remote_button import RemoteButton

AMPLIFIER_BUTTONS = (
    RemoteButton.VOLUME_UP,
    RemoteButton.VOLUME_DOWN,
    RemoteButton.MUTE,
)

PLAYER_BUTTONS = (
    RemoteButton.RED, RemoteButton.GREEN, RemoteButton.YELLOW, RemoteButton.BLUE,
    RemoteButton.GUIDE, RemoteButton.INFO,
    RemoteButton.EXIT, RemoteButton.MENU,
    RemoteButton.DIRECTION_UP, RemoteButton.DIRECTION_DOWN,
    RemoteButton.DIRECTION_LEFT, RemoteButton.DIRECTION_RIGHT,
    RemoteButton.SELECT, RemoteButton.BACK,
    RemoteButton.VOLUME_UP, RemoteButton.VOLUME_DOWN, RemoteButton.MUTE,
    RemoteButton.CHANNEL_UP, RemoteButton.CHANNEL_DOWN,
    RemoteButton.REWIND, RemoteButton.FAST_FORWARD,
    RemoteButton.PLAY, RemoteButton.PAUSE, RemoteButton.PLAYPAUSE,
    RemoteButton.STOP, RemoteButton.RECORD,
    RemoteButton.NUMBER_ONE, RemoteButton.NUMBER_TWO, RemoteButton.NUMBER_THREE,
    RemoteButton.NUMBER_FOUR, RemoteButton.NUMBER_FIVE, RemoteButton.NUMBER_SIX,
    RemoteButton.NUMBER_SEVEN, RemoteButton.NUMBER_EIGHT, RemoteButton.NUMBER_NINE,
    RemoteButton.NUMBER_ZERO,
)


def assign_buttons(devices: Iterable[Device]) -> dict[RemoteButton, Command]:
    """Decides which of a scene's devices should handle each button.

    The first amplifier handles volume; the first player (or, failing that,
    the first display) handles everything else and also volume if no amplifier
    provides it. Buttons no device can handle are left out.
    """
    devices = list(devices)
    assignment: dict[RemoteButton, Command] = {}

    amplifier = _first_of_type(devices, DeviceType.AMPLIFIER)
    if amplifier is not None:
        _assign(assignment, amplifier, AMPLIFIER_BUTTONS)

    player = _first_of_type(devices, DeviceType.PLAYER) or _first_of_type(devices, DeviceType.DISPLAY)
    if player is not None:
        _assign(assignment, player, PLAYER_BUTTONS)

    return assignment


def _first_of_type(devices: list[Device], device_type: DeviceType) -> Device | None:
    return next((device for device in devices if device.type == device_type), None)


def _assign(assignment: dict[RemoteButton, Command], device: Device, buttons: Iterable[RemoteButton]) -> None:
    commands: dict[RemoteButton, Command] = {}
    for command in device.commands:
        commands.setdefault(command.button, command)

    for button in buttons:
        if button in commands:
            assignment.setdefault(button, commands[button])
