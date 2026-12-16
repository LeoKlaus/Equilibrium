from collections.abc import Sequence

from fastapi import APIRouter, HTTPException
from sqlmodel import select

from api.dependencies import CommandDispatcherDep
from api.models.command import Command, CommandBase, CommandWithRelationships
from api.models.command_type import CommandType
from api.models.device import Device
from api.models.integration_action import IntegrationAction
from db_manager.db_manager import SessionDep
from hub.event_bus import Directive

router = APIRouter(
    prefix="/commands",
    tags=["Commands"],
    responses={404: {"description": "Not found"}}
)

def _validate(db_command: Command) -> None:
    if db_command.type == CommandType.IR and not db_command.ir_action:
        raise HTTPException(status_code=400, detail="IR commands can only be created via WebSocket. Please use the /ws/commands endpoint.")
    elif db_command.type == CommandType.NETWORK and not db_command.host:
        raise HTTPException(status_code=400, detail="Network commands require a host to be set.")
    elif db_command.type == CommandType.NETWORK and not db_command.method:
        raise HTTPException(status_code=400, detail="Network commands require a method to be set.")
    elif db_command.type == CommandType.BLUETOOTH and not db_command.bt_action and not db_command.bt_media_action:
        raise HTTPException(status_code=400, detail="Bluetooth commands require either an action or a media action.")
    elif db_command.type == CommandType.INTEGRATION and not db_command.integration_action:
        raise HTTPException(status_code=400, detail="Integration commands require an integration action.")
    elif db_command.integration_action == IntegrationAction.TOGGLE_LIGHT and not db_command.integration_entity:
        raise HTTPException(status_code=400, detail="A toggle_light command requires an entity.")
    elif db_command.type == CommandType.SCRIPT and not db_command.script_path:
        raise HTTPException(status_code=400, detail="Script commands require a script_path to be set.")


@router.post("/", response_model=CommandWithRelationships)
def create_command(command: CommandBase, session: SessionDep) -> Command:
    db_command = Command.model_validate(command)
    _validate(db_command)

    if command.device_id is not None:
        db_device = session.get(Device, command.device_id)
        if not db_device:
            raise HTTPException(status_code=400, detail=f"There is no device with id {command.device_id}.")
        db_command.device = db_device

    session.add(db_command)
    session.commit()
    session.refresh(db_command)
    return db_command

@router.get("/", response_model=list[CommandWithRelationships])
def list_commands(session: SessionDep) -> Sequence[Command]:
    commands = session.exec(select(Command)).all()
    return commands

@router.get("/{command_id}", response_model=CommandWithRelationships)
def show_command(command_id: int, session: SessionDep) -> Command:
    command = session.get(Command, command_id)
    if not command:
        raise HTTPException(status_code=404, detail="Command not found")
    return command

@router.put(
    "/{command_id}",
    response_model=CommandWithRelationships,
    description="Replaces everything about a command except its type and recorded IR signal. Fields left out are cleared.",
)
def update_command(command_id: int, command: CommandBase, session: SessionDep) -> Command:
    db_command = session.get(Command, command_id)
    if not db_command:
        raise HTTPException(status_code=404, detail="Command not found")
    if command.type != db_command.type:
        raise HTTPException(status_code=400, detail="A command's type can't be changed. Create a new command instead.")

    if command.device_id is not None and not session.get(Device, command.device_id):
        raise HTTPException(status_code=400, detail=f"There is no device with id {command.device_id}.")

    db_command.sqlmodel_update(command.model_dump())
    _validate(db_command)

    session.add(db_command)
    session.commit()
    session.refresh(db_command)
    return db_command


@router.post("/{command_id}/send")
async def send_command(command_id: int, command_dispatcher: CommandDispatcherDep):
    await command_dispatcher.dispatch(Directive(command_id=command_id))
    return "Command sent"


@router.delete("/{command_id}")
def delete_command(command_id: int, session: SessionDep):
    command = session.get(Command, command_id)
    if not command:
        raise HTTPException(status_code=404, detail="Command not found")
    session.delete(command)
    session.commit()
    return {"ok": True}