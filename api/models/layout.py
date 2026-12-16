from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LAYOUT_VERSION = 1
MAX_COLUMNS = 12
MAX_ROWS = 30
MAX_PAGES = 8


class Slot(BaseModel):
    """What a button-like element triggers, with optional presentation overrides."""

    model_config = ConfigDict(extra="allow")

    command_id: int | None = None
    label: str | None = None
    icon_id: int | None = None
    symbol: str | None = None


class ButtonConfig(Slot):
    pass


class DpadConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    up: Slot | None = None
    down: Slot | None = None
    left: Slot | None = None
    right: Slot | None = None
    select: Slot | None = None
    top_left: Slot | None = None
    top_right: Slot | None = None
    bottom_left: Slot | None = None
    bottom_right: Slot | None = None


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

        config = spec.config.model_validate(self.config)
        self._fits_controls(config)
        return self

    def _fits_controls(self, config: BaseModel) -> None:
        if isinstance(config, TransportConfig) and len(config.buttons) > self.w * self.h:
            raise ValueError(f"transport of {self.w}x{self.h} can hold at most {self.w * self.h} buttons, got {len(config.buttons)}")
        if isinstance(config, RockerConfig) and config.center is not None and self.h < 3:
            raise ValueError(f"rocker with a center control needs a height of at least 3, got {self.h}")


class LayoutPage(BaseModel):
    id: str = Field(min_length=1)
    columns: int = Field(ge=1, le=MAX_COLUMNS)
    rows: int = Field(ge=1, le=MAX_ROWS)
    cells: list[LayoutCell] = Field(default_factory=list)


class Layout(BaseModel):
    version: int = LAYOUT_VERSION
    pages: list[LayoutPage] = Field(min_length=1, max_length=MAX_PAGES)

    @model_validator(mode="after")
    def _is_consistent(self) -> "Layout":
        if self.version != LAYOUT_VERSION:
            raise ValueError(f"Unsupported layout version {self.version}")

        page_ids: set[str] = set()
        cell_ids: set[str] = set()
        for page in self.pages:
            if page.id in page_ids:
                raise ValueError(f"Duplicate page id {page.id!r}")
            page_ids.add(page.id)
            Layout._check_cells(page, cell_ids)

        return self

    @staticmethod
    def _check_cells(page: LayoutPage, cell_ids: set[str]) -> None:
        occupied: dict[tuple[int, int], str] = {}

        for cell in page.cells:
            if cell.id in cell_ids:
                raise ValueError(f"Duplicate cell id {cell.id!r}")
            cell_ids.add(cell.id)

            if cell.x + cell.w > page.columns or cell.y + cell.h > page.rows:
                raise ValueError(f"Cell {cell.id!r} doesn't fit into {page.columns}x{page.rows}")

            for x in range(cell.x, cell.x + cell.w):
                for y in range(cell.y, cell.y + cell.h):
                    other = occupied.setdefault((x, y), cell.id)
                    if other != cell.id:
                        raise ValueError(f"Cells {other!r} and {cell.id!r} overlap")


class LayoutResponse(BaseModel):
    is_default: bool
    layout: Layout


class ComponentInfo(BaseModel):
    type: str
    min_w: int
    min_h: int
    max_w: int | None
    max_h: int | None


class LayoutCatalog(BaseModel):
    max_columns: int
    max_rows: int
    max_pages: int
    components: list[ComponentInfo]


def layout_catalog() -> LayoutCatalog:
    return LayoutCatalog(
        max_columns=MAX_COLUMNS,
        max_rows=MAX_ROWS,
        max_pages=MAX_PAGES,
        components=[
            ComponentInfo(type=name, min_w=spec.min_w, min_h=spec.min_h, max_w=spec.max_w, max_h=spec.max_h)
            for name, spec in COMPONENTS.items()
        ],
    )
