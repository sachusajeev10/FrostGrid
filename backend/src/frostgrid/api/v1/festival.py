"""Festival configuration endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from frostgrid.api.dependencies import get_default_festival_config
from frostgrid.schemas.festival import FestivalConfig

router = APIRouter(prefix="/festival", tags=["festival"])


@router.get("/default", response_model=FestivalConfig)
def read_default_festival(
    config: Annotated[FestivalConfig, Depends(get_default_festival_config)],
) -> FestivalConfig:
    """Return the validated synthetic baseline Christmas market configuration."""
    return config
