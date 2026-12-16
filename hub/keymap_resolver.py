import json
import logging
from dataclasses import dataclass

from sqlmodel import Session

from api.models.command import Command
from api.models.scene import Scene
from db_manager.db_manager import engine
from hub.button_assignment import assign_buttons
from hub.event_bus import Directive


@dataclass(frozen=True)
class StopScene:
    pass


@dataclass(frozen=True)
class StartScene:
    scene_id: int


@dataclass(frozen=True)
class SendDirective:
    directive: Directive


ButtonResolution = StopScene | StartScene | SendDirective


class KeymapResolver:
    """Owns the active keymap and resolves a raw button press into an action.

    Also owns the Command cache, since it's populated as a side effect of
    which keymap is active - CommandDispatcher reads it via get_command()
    rather than hitting the DB on every dispatch.
    """

    logger = logging.getLogger(__package__)

    _STOP_BUTTON = "Off"

    def __init__(self, config_dir: str = "config") -> None:
        self._config_dir = config_dir
        self._keymap: dict[str, int] = {}
        self._keymap_scene: dict[str, int] = {}
        self._cached_commands: dict[int, Command] = {}

    def load_key_map(self, keymap_name: str = "default") -> None:
        self._keymap_scene = self._read_keymap_file("scenes")
        self._keymap = self._read_keymap_file(keymap_name)

        self._cached_commands = {}
        for command_id in self._keymap.values():
            if command_id:
                self.get_command(command_id)

        self.logger.debug(f"Loaded keymap {keymap_name}")

    def _read_keymap_file(self, name: str) -> dict[str, int]:
        path = f"{self._config_dir}/keymap_{name}.json"
        try:
            with open(path) as file:
                return json.loads(file.read())
        except (OSError, ValueError) as e:
            self.logger.warning(f"Could not load keymap \"{path}\" ({e}). Using an empty keymap.")
            return {}

    def get_command(self, command_id: int) -> Command | None:
        cached = self._cached_commands.get(command_id)
        if cached is not None:
            return cached

        with Session(engine) as session:
            command = session.get(Command, command_id)

        if command is not None:
            self._cached_commands[command_id] = command
        return command

    def resolve(self, button: str) -> ButtonResolution | None:
        if button == self._STOP_BUTTON:
            return StopScene()

        scene_id = self._keymap_scene.get(button)
        if scene_id is not None:
            return StartScene(scene_id)

        command_id = self._keymap.get(button)
        if command_id is not None:
            return SendDirective(Directive(command_id=command_id, press_without_release=True))

        return None

    def suggest_keymap(self, scene: Scene) -> dict[str, int | None]:
        try:
            with open(f"{self._config_dir}/remote_keymap.json") as file:
                keymap_json = json.loads(file.read())
        except FileNotFoundError:
            self.logger.warning(
                f"\"{self._config_dir}/remote_keymap.json\" could not be opened. Can't generate suggested keymap."
            )
            return {}

        available_buttons: dict[str, str] = {}
        keymap_suggestion: dict[str, int | None] = {}

        for key, value in keymap_json.items():
            available_buttons[value["button"]] = key
            keymap_suggestion[key] = None

        for button, command in assign_buttons(scene.devices).items():
            key = available_buttons.get(button)
            if key is not None:
                keymap_suggestion[key] = command.id

        return keymap_suggestion
