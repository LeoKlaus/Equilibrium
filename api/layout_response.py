from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from api import logger
from api.models.layout import Layout, LayoutResponse


def layout_response(saved: dict[str, Any] | None, default: Callable[[], Layout]) -> LayoutResponse:
    """The saved layout, or the generated default if there is none or the saved one is no longer valid."""
    if saved is not None:
        try:
            return LayoutResponse(is_default=False, layout=Layout.model_validate(saved))
        except ValidationError:
            logger.warning("Ignoring a saved layout that is no longer valid, using the default")
    return LayoutResponse(is_default=True, layout=default())
