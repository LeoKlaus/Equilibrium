import asyncio
import contextlib
import inspect
import logging
from functools import partial

from fastapi import FastAPI

from api.models.health import ComponentHealth, ComponentStatus
from ble_keyboard.ble_keyboard import BleKeyboard
from ha_manager.ha_manager import HaManager
from hub.bluetooth_status_forwarder import BluetoothStatusForwarder
from hub.command_dispatcher import CommandDispatcher
from hub.event_bus import EventBus
from hub.health import HealthCheck, run_check
from hub.input_router import InputRouter
from hub.interfaces import (
    ActionExecutor,
    BleKeyboardProtocol,
    BluetoothStatusSource,
    HealthReporting,
    InputSource,
    IrManagerProtocol,
)
from hub.keymap_resolver import KeymapResolver
from hub.scene_manager import SceneManager
from hub.status_store import StatusStore
from ir_manager.ir_manager import IrManager
from network_executor.network_executor import NetworkExecutor
from rf_manager.rf_manager import RfInput
from script_executor.script_executor import ScriptExecutor
from webhooks.dispatcher import WebhookDispatcher


class Hub:
    """Composition root. Owns the EventBus and the registries of
    InputSources/ActionExecutors, and their start/stop lifecycle.

    Registration is explicit (register_source/register_executor) - Hub
    only ever depends on the InputSource/ActionExecutor interfaces, never
    on concrete hardware modules.
    """

    logger = logging.getLogger(__package__)

    def __init__(self, config_dir: str = "config", webhook_dispatcher: WebhookDispatcher | None = None) -> None:
        self._config_dir = config_dir
        self.webhook_dispatcher = webhook_dispatcher

        self.bus = EventBus()
        self._sources: list[InputSource] = []
        self._executors: dict[str, ActionExecutor] = {}
        self._source_tasks: list[asyncio.Task] = []
        self._bus_task: asyncio.Task | None = None
        self._assembled = False

        self.status_store: StatusStore | None = None
        self.keymap_resolver: KeymapResolver | None = None
        self.command_dispatcher: CommandDispatcher | None = None
        self.scene_manager: SceneManager | None = None
        self.input_router: InputRouter | None = None
        self.bluetooth_status_forwarder: BluetoothStatusForwarder | None = None

    @property
    def sources(self) -> list[InputSource]:
        return self._sources

    @property
    def executors(self) -> dict[str, ActionExecutor]:
        return self._executors

    def register_source(self, source: InputSource) -> None:
        self._sources.append(source)

    def register_executor(self, executor: ActionExecutor) -> None:
        self._executors[executor.name] = executor

    def mount_routers(self, app: FastAPI) -> None:
        """Include the router of every registered source/executor that has
        one. Modules without a router (most of them) are unaffected - this
        is how a module exposes extra capability-specific endpoints (BLE
        pairing, IR recording) without the main app hardcoding what those
        are.
        """
        modules: list[InputSource | ActionExecutor] = [*self._sources, *self._executors.values()]
        for module in modules:
            if module.router is not None:
                app.include_router(module.router)

    def build_modules_manifest(self) -> list[dict]:
        """Describe every registered source/executor: name, capabilities,
        and the paths of whatever router it owns (keyed by route name).
        Lets a client discover what's actually available without
        hardcoding routes - see architecture.md's "Client API discovery".
        """
        manifest = []
        modules: list[InputSource | ActionExecutor] = [*self._sources, *self._executors.values()]
        for module in modules:
            endpoints = {}
            if module.router is not None:
                endpoints = {route.name: route.path for route in module.router.routes}  # type: ignore[attr-defined]  # every route an APIRouter decorator produces is a Route/WebSocketRoute, which do have these
            manifest.append({
                "name": module.name,
                "capabilities": list(module.capabilities),
                "endpoints": endpoints,
            })

        if self.webhook_dispatcher is not None:
            manifest.append({
                "name": self.webhook_dispatcher.name,
                "capabilities": list(self.webhook_dispatcher.capabilities),
                "endpoints": {},
            })
        return manifest

    async def check_health(self) -> list[ComponentHealth]:
        """Health of every registered module that can report one.

        Every InputSource is covered even if it implements nothing itself,
        because Hub owns its task: one that crashed (e.g. the RF receive
        loop hitting an SPI error) would otherwise die silently with only a
        traceback nobody reads until shutdown.

        Executors are only included if they implement HealthReporting
        """
        checks: list[tuple[str, HealthCheck]] = []

        for index, source in enumerate(self._sources):
            task = self._source_tasks[index] if index < len(self._source_tasks) else None
            checks.append((source.name, partial(self._check_source, source, task)))

        for executor in self._executors.values():
            if isinstance(executor, HealthReporting):
                checks.append((executor.name, executor.health))

        return list(await asyncio.gather(*(run_check(name, check) for name, check in checks)))

    @staticmethod
    async def _check_source(source: InputSource, task: asyncio.Task | None) -> ComponentHealth:
        # A crash outranks whatever the module itself would say - its
        # cached state can't know the loop that maintains it is gone.
        if task is not None and task.done() and not task.cancelled():
            error = task.exception()
            if error is not None:
                return ComponentHealth(
                    name=source.name,
                    status=ComponentStatus.DOWN,
                    detail=f"Task crashed: {type(error).__name__}: {error}",
                )

        if isinstance(source, HealthReporting):
            return await source.health()

        # start() is meant to run forever; with nothing from the module to
        # explain an early return, it ending is itself the problem.
        if task is not None and task.done():
            return ComponentHealth(name=source.name, status=ComponentStatus.DOWN, detail="Task exited unexpectedly")
        return ComponentHealth(name=source.name, status=ComponentStatus.OK)

    def assemble(self) -> None:
        """Build StatusStore/KeymapResolver/CommandDispatcher/SceneManager/
        InputRouter from whatever's been registered so far, and subscribe
        InputRouter to the bus. Idempotent - only the first call does
        anything. Must run after all sources/executors are registered;
        start() calls this itself so callers can't get the order wrong.
        """
        if self._assembled:
            return

        ble_keyboard = self._executors.get("bluetooth")
        assert ble_keyboard is None or isinstance(ble_keyboard, BleKeyboardProtocol)
        bluetooth_source = ble_keyboard if isinstance(ble_keyboard, BluetoothStatusSource) else None

        self.status_store = StatusStore(
            bluetooth_device_resolver=bluetooth_source.bluetooth_device if bluetooth_source else None
        )
        self.keymap_resolver = KeymapResolver(config_dir=self._config_dir)
        self.command_dispatcher = CommandDispatcher(self.status_store, self.keymap_resolver, self._executors)
        if bluetooth_source is not None:
            self.bluetooth_status_forwarder = BluetoothStatusForwarder(bluetooth_source.state, self.status_store)

        ir_manager = self._executors.get("ir")
        assert ir_manager is None or isinstance(ir_manager, IrManagerProtocol)

        self.scene_manager = SceneManager(
            self.status_store, self.keymap_resolver, self.command_dispatcher, ble_keyboard, self.bus
        )
        self.input_router = InputRouter(
            self.keymap_resolver, self.scene_manager, self.command_dispatcher, ble_keyboard, ir_manager
        )
        self.input_router.subscribe(self.bus)
        if self.webhook_dispatcher is not None:
            self.webhook_dispatcher.subscribe(self.bus)

        self._assembled = True

    @classmethod
    async def create(
        cls,
        rf_addresses: list[bytes] | None = None,
        ha_url: str | None = None,
        ha_token: str | None = None,
        scripts_dir: str | None = None,
        ble_auto_pair: bool = True,
        webhook_dispatcher: WebhookDispatcher | None = None,
        dev: bool = False,
        config_dir: str = "config",
    ) -> "Hub":
        """Build a Hub with the real hardware/protocol modules registered.

        dev=True skips everything that touches actual hardware (RF, BLE,
        IR)

        scripts_dir is the explicit opt-in for ScriptExecutor: leave it
        None to keep script commands disabled. Since Commands (including
        script_path) are created through the HTTP API, enabling this
        lets anything with API access run arbitrary executables from
        that directory - only set it if you trust every API client.

        webhook_dispatcher is the explicit opt-in for webhooks: leave it
        None to keep them disabled. Webhooks are created through the HTTP
        API
        """
        hub = cls(config_dir=config_dir, webhook_dispatcher=webhook_dispatcher)

        if not dev:
            hub.register_source(RfInput(addresses=rf_addresses or [], config_dir=config_dir))
            hub.register_executor(await BleKeyboard.create(auto_pair=ble_auto_pair))
            hub.register_executor(IrManager())

        if ha_url is not None and ha_token is not None:
            hub.register_executor(HaManager(ha_url, ha_token))

        hub.register_executor(NetworkExecutor())

        if webhook_dispatcher is not None:
            hub.logger.warning(
                "Webhooks are ENABLED. Anything with access to the HTTP API can make this hub send "
                "HTTP requests to any host it can reach - only enable this if you trust everything "
                " with access to the HTTP API."
            )

        if scripts_dir is not None:
            hub.logger.warning(
                f"Script execution is ENABLED (scripts_dir={scripts_dir}). Commands with a "
                f"script_path will run executables from that directory - only enable this if "
                f"you trust everything with access to the HTTP API."
            )
            hub.register_executor(ScriptExecutor(scripts_dir=scripts_dir))

        hub.assemble()
        assert hub.keymap_resolver is not None  # assemble() always sets it

        try:
            hub.keymap_resolver.load_key_map()
        except FileNotFoundError:
            hub.logger.warning("Couldn't find \"keymap_default.json\", no keymap will be active.")

        return hub

    async def start(self) -> None:
        self.assemble()
        self._bus_task = asyncio.create_task(self.bus.run())
        self._source_tasks = [asyncio.create_task(source.start(self.bus)) for source in self._sources]

    async def shutdown(self) -> None:
        if self.command_dispatcher is not None:
            await self.command_dispatcher.shutdown()

        for source in self._sources:
            await self._stop(source)

        tasks = [*self._source_tasks]
        if self._bus_task is not None:
            tasks.append(self._bus_task)

        for task in tasks:
            task.cancel()
        for task in tasks:
            try:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            except Exception:
                # A task that crashed earlier (see check_health) re-raises
                # here. That must not abort shutdown and leave the remaining
                # tasks un-awaited - and this is the first place its
                # traceback gets logged at all.
                self.logger.exception("A hub task had crashed before shutdown")

        if self.webhook_dispatcher is not None:
            await self._stop(self.webhook_dispatcher)

        for executor in self._executors.values():
            await self._stop(executor)

    async def _stop(self, module: InputSource | ActionExecutor | WebhookDispatcher) -> None:
        """Calls the module's optional stop()."""
        stop = getattr(module, "stop", None)
        if stop is None:
            return
        try:
            result = stop()
            if inspect.isawaitable(result):
                await result
        except Exception:
            self.logger.exception(f"Couldn't stop {module.name}")
