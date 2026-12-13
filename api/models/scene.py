from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, Relationship, SQLModel

from api.models.macro import Macro, MacroWithCommands, SceneMacroLink
from api.models.user_image import UserImage

if TYPE_CHECKING:
    from api.models import DeviceWithRelationships
    from api.models.device import Device

class SceneDeviceLink(SQLModel, table=True):
    scene_id: int | None = Field(default=None, foreign_key="scene.id", primary_key=True)
    device_id: int | None = Field(default=None, foreign_key="device.id", primary_key=True)

class SceneBase(SQLModel):
    name: str | None = Field(index=True)
    symbol: str | None = Field(default=None)

class ScenePost(SceneBase):
    image_id: int | None = Field(default=None)
    start_macro_id: int | None = Field(default=None)
    stop_macro_id: int | None = Field(default=None)
    bluetooth_address: str | None = Field(default=None)
    device_ids: list[int] = Field(default_factory=list)
    macro_ids: list[int] = Field(default_factory=list)
    keymap: str | None = Field(default=None)

class Scene(SceneBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    devices: list["Device"] = Relationship(back_populates="scenes", link_model=SceneDeviceLink)
    image_id: int | None = Field(default=None, foreign_key="userimage.id", ondelete="SET NULL")
    image: "UserImage" = Relationship(back_populates="scenes")
    start_macro_id: int | None = Field(default=None, foreign_key="macro.id")
    start_macro: Macro | None = Relationship(
        back_populates="scenes_start",
        sa_relationship_kwargs={"foreign_keys": "Scene.start_macro_id"}
    )
    stop_macro_id: int | None = Field(default=None, foreign_key="macro.id")
    stop_macro: Macro | None = Relationship(
        back_populates="scenes_stop",
        sa_relationship_kwargs={"foreign_keys": "Scene.stop_macro_id"}
    )
    macros: list[Macro] = Relationship(back_populates="scenes", link_model=SceneMacroLink)
    bluetooth_address: str | None = Field(default=None)
    keymap: str | None = Field(default=None)
    layout: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON), exclude=True)

class SceneWithRelationships(SceneBase):
    id: int | None
    devices: list["Device"] = []
    image: UserImage | None = None
    start_macro: MacroWithCommands | None = None
    stop_macro: MacroWithCommands | None = None
    macros: list[MacroWithCommands] = []
    bluetooth_address: str | None = None
    keymap: str | None = None

class SceneWithRelationshipsAndFullDevices(SceneBase):
    id: int | None
    devices: list["DeviceWithRelationships"] = []
    image: UserImage | None = None
    start_macro: MacroWithCommands | None = None
    stop_macro: MacroWithCommands | None = None
    macros: list[MacroWithCommands] = []
    bluetooth_address: str | None = None
    keymap: str | None = None