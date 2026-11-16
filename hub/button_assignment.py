from collections.abc import Iterable

from api.models.command import Command
from api.models.device import Device
from api.models.device_type import DeviceType
from api.models.remote_button import RemoteButton

VOLUME_BUTTONS = (
    RemoteButton.VOLUME_UP,
    RemoteButton.VOLUME_DOWN,
    RemoteButton.MUTE,
)

PLAYER_BUTTONS = (
    RemoteButton.RED, RemoteButton.GREEN, RemoteButton.YELLOW, RemoteButton.BLUE,
    RemoteButton.GUIDE, RemoteButton.INFO,
    RemoteButton.EXIT, RemoteButton.MENU, RemoteButton.HOME,
    RemoteButton.DIRECTION_UP, RemoteButton.DIRECTION_DOWN,
    RemoteButton.DIRECTION_LEFT, RemoteButton.DIRECTION_RIGHT,
    RemoteButton.SELECT, RemoteButton.BACK,
    RemoteButton.CHANNEL_UP, RemoteButton.CHANNEL_DOWN,
    RemoteButton.REWIND, RemoteButton.FAST_FORWARD,
    RemoteButton.PLAY, RemoteButton.PAUSE, RemoteButton.PLAYPAUSE,
    RemoteButton.STOP, RemoteButton.RECORD,
    RemoteButton.NEXT_TRACK, RemoteButton.PREVIOUS_TRACK,
    RemoteButton.NUMBER_ONE, RemoteButton.NUMBER_TWO, RemoteButton.NUMBER_THREE,
    RemoteButton.NUMBER_FOUR, RemoteButton.NUMBER_FIVE, RemoteButton.NUMBER_SIX,
    RemoteButton.NUMBER_SEVEN, RemoteButton.NUMBER_EIGHT, RemoteButton.NUMBER_NINE,
    RemoteButton.NUMBER_ZERO,
)


def assign_buttons(devices: Iterable[Device]) -> dict[RemoteButton, Command]:
    """Decides which of a scene's devices should handle each button.

    The first player (or, failing that, the first display) handles everything
    except volume. Volume goes to the first of amplifier, player and display
    that has any volume command. Buttons no device can handle are left out.
    """
    devices = list(devices)
    amplifier = _first_of_type(devices, DeviceType.AMPLIFIER)
    player = _first_of_type(devices, DeviceType.PLAYER)
    display = _first_of_type(devices, DeviceType.DISPLAY)

    assignment: dict[RemoteButton, Command] = {}

    controller = player or display
    if controller is not None:
        assignment.update(_commands_for(controller, PLAYER_BUTTONS))

    for candidate in (amplifier, player, display):
        if candidate is not None:
            volume = _commands_for(candidate, VOLUME_BUTTONS)
            if volume:
                assignment.update(volume)
                break

    return assignment


def _first_of_type(devices: list[Device], device_type: DeviceType) -> Device | None:
    return next((device for device in devices if device.type == device_type), None)


def first_commands_by_button(device: Device) -> dict[RemoteButton, Command]:
    first_by_button: dict[RemoteButton, Command] = {}
    for command in device.commands:
        first_by_button.setdefault(command.button, command)
    return first_by_button


def _commands_for(device: Device, buttons: Iterable[RemoteButton]) -> dict[RemoteButton, Command]:
    first_by_button = first_commands_by_button(device)
    return {button: first_by_button[button] for button in buttons if button in first_by_button}
