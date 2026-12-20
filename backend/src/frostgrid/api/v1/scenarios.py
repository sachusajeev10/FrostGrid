"""Scenario stress-testing and recovery API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from frostgrid.api.dependencies import get_default_festival_config
from frostgrid.engine.scenario import get_scenario_presets, run_scenario_analysis
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.scenario import ScenarioRunResult, ScenarioSpec

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get("/presets", response_model=list[ScenarioSpec])
def list_scenario_presets() -> list[ScenarioSpec]:
    """Return all six predefined winter-festival crisis presets."""
    return list(get_scenario_presets())


@router.post("/run", response_model=ScenarioRunResult)
def execute_scenario(
    spec: ScenarioSpec,
    config: Annotated[FestivalConfig, Depends(get_default_festival_config)],
) -> ScenarioRunResult:
    """Execute an isolated crisis scenario with LP recovery and restoration timeline."""
    return run_scenario_analysis(baseline=config, spec=spec)
