"""Constrained LP optimisation endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from frostgrid.api.dependencies import get_default_festival_config
from frostgrid.engine.optimisation import optimise_dispatch
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.optimisation import OptimisationCosts, OptimisationResult

router = APIRouter(prefix="/optimise", tags=["optimisation"])


class OptimiseRequest(BaseModel):
    """Parameters controlling the SciPy HiGHS LP optimisation run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    strict_critical_protection: bool = False
    terminal_soc_target_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    include_baseline_comparison: bool = True
    costs: OptimisationCosts | None = None


@router.post("", response_model=OptimisationResult)
def run_optimisation(
    config: Annotated[FestivalConfig, Depends(get_default_festival_config)],
    payload: OptimiseRequest | None = None,
) -> OptimisationResult:
    """Solve the 24-hour microgrid dispatch LP and return audited results & explanations."""
    req = payload or OptimiseRequest()
    return optimise_dispatch(
        config=config,
        costs=req.costs,
        strict_critical_protection=req.strict_critical_protection,
        terminal_soc_target_fraction=req.terminal_soc_target_fraction,
        include_baseline_comparison=req.include_baseline_comparison,
    )
