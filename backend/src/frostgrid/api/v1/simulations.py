"""Simulation execution endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from frostgrid.api.dependencies import get_default_festival_config
from frostgrid.core.enums import DispatchMode
from frostgrid.core.errors import InfeasibleDispatchError
from frostgrid.engine.optimisation import optimise_dispatch
from frostgrid.engine.simulation import run_simulation
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.simulation import SimulationResult

router = APIRouter(prefix="/simulations", tags=["simulations"])


class BaselineSimulationRequest(BaseModel):
    """Parameters for running the 24-hour baseline simulation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dispatch_mode: DispatchMode = DispatchMode.RULE_BASED


@router.post("/baseline", response_model=SimulationResult)
def simulate_baseline(
    config: Annotated[FestivalConfig, Depends(get_default_festival_config)],
    payload: BaselineSimulationRequest | None = None,
) -> SimulationResult:
    """Run the deterministic 96-step baseline simulation from festival_config.json."""
    req = payload or BaselineSimulationRequest()
    if req.dispatch_mode == DispatchMode.OPTIMISED_LP:
        opt = optimise_dispatch(config, include_baseline_comparison=False)
        if opt.simulation_result is None:
            raise InfeasibleDispatchError(
                opt.solver_message,
                details={"status": opt.status, "solver_status_code": opt.solver_status_code},
            )
        return opt.simulation_result
    return run_simulation(config, dispatch_mode=DispatchMode.RULE_BASED)
