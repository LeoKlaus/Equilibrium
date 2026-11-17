from fastapi import APIRouter

from api.models.layout import LayoutCatalog, layout_catalog

router = APIRouter(prefix="/layout", tags=["Layout"])


@router.get("/components", response_model=LayoutCatalog, description="The component types a layout can contain, with their size limits.")
def read_layout_catalog() -> LayoutCatalog:
    return layout_catalog()
