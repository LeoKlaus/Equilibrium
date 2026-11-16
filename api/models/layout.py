from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LAYOUT_VERSION = 1
MAX_COLUMNS = 12
MAX_ROWS = 30


class Slot(BaseModel):
    """What a button-like element triggers, with optional presentation overrides."""

    model_config = ConfigDict(extra="allow")

    command_id: int | None = None
    label: str | None = None
    icon_id: int | None = None


class ButtonConfig(Slot):
    pass


class DpadConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    up: Slot | None = None
    down: Slot | None = None
    left: Slot | None = None
    right: Slot | None = None
    select: Slot | None = None


class RockerConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    plus: Slot | None = None
    minus: Slot | None = None
    center: Slot | None = None


class TransportConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    buttons: list[Slot] = Field(default_factory=list, max_length=MAX_COLUMNS)


class NumpadConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    digits: dict[str, Slot] = Field(default_factory=dict)

    @field_validator("digits")
    @classmethod
    def _digits_are_single_digits(cls, digits: dict[str, Slot]) -> dict[str, Slot]:
        invalid = [key for key in digits if key not in "0123456789" or len(key) != 1]
        if invalid:
            raise ValueError(f"digits keys must be 0-9, got {invalid}")
        return digits


class ColorsConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    red: Slot | None = None
    green: Slot | None = None
    yellow: Slot | None = None
    blue: Slot | None = None


@dataclass(frozen=True)
class ComponentSpec:
    config: type[BaseModel]
    min_w: int = 1
    min_h: int = 1
    max_w: int | None = None
    max_h: int | None = None


COMPONENTS: dict[str, ComponentSpec] = {
    "button": ComponentSpec(ButtonConfig),
    "dpad": ComponentSpec(DpadConfig, min_w=3, min_h=3, max_w=6, max_h=6),
    "rocker": ComponentSpec(RockerConfig, max_w=2, min_h=2, max_h=4),
    "transport": ComponentSpec(TransportConfig, min_w=3, max_h=2),
    "numpad": ComponentSpec(NumpadConfig, min_w=3, min_h=4, max_w=6, max_h=8),
    "colors": ComponentSpec(ColorsConfig, min_w=4, max_h=2),
}


class LayoutCell(BaseModel):
    id: str = Field(min_length=1)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1)
    h: int = Field(ge=1)
    type: str = Field(min_length=1)
    config: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _matches_component_spec(self) -> "LayoutCell":
        spec = COMPONENTS.get(self.type)
        if spec is None:
            return self

        if self.w < spec.min_w or self.h < spec.min_h:
            raise ValueError(f"{self.type} needs at least {spec.min_w}x{spec.min_h}, got {self.w}x{self.h}")
        if (spec.max_w is not None and self.w > spec.max_w) or (spec.max_h is not None and self.h > spec.max_h):
            raise ValueError(f"{self.type} can be at most {spec.max_w or 'any'}x{spec.max_h or 'any'}, got {self.w}x{self.h}")

        spec.config.model_validate(self.config)
        return self


class Layout(BaseModel):
    version: int = LAYOUT_VERSION
    columns: int = Field(ge=1, le=MAX_COLUMNS)
    rows: int = Field(ge=1, le=MAX_ROWS)
    cells: list[LayoutCell] = Field(default_factory=list)

    @model_validator(mode="after")
    def _cells_fit_the_grid(self) -> "Layout":
        if self.version != LAYOUT_VERSION:
            raise ValueError(f"Unsupported layout version {self.version}")

        ids: set[str] = set()
        occupied: dict[tuple[int, int], str] = {}

        for cell in self.cells:
            if cell.id in ids:
                raise ValueError(f"Duplicate cell id {cell.id!r}")
            ids.add(cell.id)

            if cell.x + cell.w > self.columns or cell.y + cell.h > self.rows:
                raise ValueError(f"Cell {cell.id!r} doesn't fit into {self.columns}x{self.rows}")

            for x in range(cell.x, cell.x + cell.w):
                for y in range(cell.y, cell.y + cell.h):
                    other = occupied.setdefault((x, y), cell.id)
                    if other != cell.id:
                        raise ValueError(f"Cells {other!r} and {cell.id!r} overlap")

        return self
