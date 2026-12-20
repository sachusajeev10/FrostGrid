"""Energy Resilience Passport API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from frostgrid.api.dependencies import get_default_festival_config
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.passport import ResiliencePassport
from frostgrid.services.resilience import generate_resilience_passport

router = APIRouter(prefix="/resilience", tags=["resilience"])


@router.get("/passport", response_model=ResiliencePassport)
def read_resilience_passport(
    config: Annotated[FestivalConfig, Depends(get_default_festival_config)],
) -> ResiliencePassport:
    """Compute and return the Energy Resilience Passport (Baseline vs Improved)."""
    return generate_resilience_passport(config)
