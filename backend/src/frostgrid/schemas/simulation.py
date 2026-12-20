"""Validated output schemas for FrostGrid's 96-step microgrid simulation engine."""

from __future__ import annotations

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from frostgrid.core.constants import DT_HOURS, STEPS_PER_DAY
from frostgrid.core.enums import DispatchMode, LoadCriticality, ZoneId
from frostgrid.schemas.common import ProvenanceMeta


class LoadStepAllocation(BaseModel):
    """Per-load demand and supply allocation at a single 15-minute step (kW)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    load_id: str
    zone_id: ZoneId
    criticality: LoadCriticality
    demand_kw: float = Field(ge=0.0)
    served_kw: float = Field(ge=0.0)
    flexible_curtailed_kw: float = Field(ge=0.0)
    unserved_kw: float = Field(ge=0.0)


class BusStepState(BaseModel):
    """Complete single-bus energy balance state for one 15-minute interval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    step: int = Field(ge=0, lt=STEPS_PER_DAY)
    hour_label: str
    ambient_temp_c: float
    effective_irradiance_wm2: float = Field(ge=0.0)
    occupancy_fraction: float = Field(ge=0.0, le=1.0)

    # Demand side (kW)
    total_demand_kw: float = Field(ge=0.0)
    heating_demand_kw: float = Field(ge=0.0)
    scheduled_demand_kw: float = Field(ge=0.0)
    served_load_kw: float = Field(ge=0.0)

    # Separate curtailment vs unserved reporting (kW)
    flexible_curtailment_kw: float = Field(ge=0.0)
    essential_unserved_kw: float = Field(ge=0.0)
    critical_unserved_kw: float = Field(ge=0.0)
    total_unserved_kw: float = Field(ge=0.0)

    # Supply & storage side (kW)
    pv_available_kw: float = Field(ge=0.0)
    pv_used_kw: float = Field(ge=0.0)
    pv_curtailment_kw: float = Field(ge=0.0)

    generator_available_kw: float = Field(ge=0.0)
    generator_output_kw: float = Field(ge=0.0)
    generator_online: bool
    generator_below_min_stable: bool = False
    generator_fuel_l: float = Field(ge=0.0)

    battery_charge_kw: float = Field(ge=0.0)
    battery_discharge_kw: float = Field(ge=0.0)
    battery_loss_kw: float = Field(ge=0.0)
    battery_soc_start_fraction: float = Field(ge=0.0, le=1.0)
    battery_soc_end_fraction: float = Field(ge=0.0, le=1.0)
    battery_energy_end_kwh: float = Field(ge=0.0)

    # Bus & balance checks (kW)
    bus_throughput_kw: float = Field(ge=0.0)
    bus_overload_kw: float = Field(ge=0.0)
    balance_residual_kw: float

    # Breakdowns
    zone_demand_kw: dict[str, float]
    zone_served_kw: dict[str, float]
    zone_curtailed_kw: dict[str, float]
    zone_unserved_kw: dict[str, float]
    load_allocations: tuple[LoadStepAllocation, ...]


class ZoneSimulationSummary(BaseModel):
    """24-hour energy summary aggregated per festival zone (kWh / kW)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    zone_id: ZoneId
    demand_kwh: float = Field(ge=0.0)
    served_kwh: float = Field(ge=0.0)
    flexible_curtailed_kwh: float = Field(ge=0.0)
    unserved_kwh: float = Field(ge=0.0)
    peak_demand_kw: float = Field(ge=0.0)


class LoadSimulationSummary(BaseModel):
    """24-hour energy summary per electrical load (kWh / kW)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    load_id: str
    zone_id: ZoneId
    criticality: LoadCriticality
    demand_kwh: float = Field(ge=0.0)
    served_kwh: float = Field(ge=0.0)
    flexible_curtailed_kwh: float = Field(ge=0.0)
    unserved_kwh: float = Field(ge=0.0)
    peak_demand_kw: float = Field(ge=0.0)


class SimulationKPIs(BaseModel):
    """Headline 24-hour microgrid performance and resilience metrics."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_demand_kwh: float = Field(ge=0.0)
    total_served_kwh: float = Field(ge=0.0)
    heating_demand_kwh: float = Field(ge=0.0)
    scheduled_demand_kwh: float = Field(ge=0.0)
    peak_demand_kw: float = Field(ge=0.0)
    peak_demand_step: int = Field(ge=0, lt=STEPS_PER_DAY)

    # Separated shortfall categories (kWh)
    flexible_curtailment_kwh: float = Field(ge=0.0)
    essential_unserved_kwh: float = Field(ge=0.0)
    critical_unserved_kwh: float = Field(ge=0.0)
    total_unserved_kwh: float = Field(ge=0.0)
    critical_service_fraction: float = Field(ge=0.0, le=1.0)
    overall_service_fraction: float = Field(ge=0.0, le=1.0)

    # Asset metrics
    pv_available_kwh: float = Field(ge=0.0)
    pv_used_kwh: float = Field(ge=0.0)
    pv_curtailment_kwh: float = Field(ge=0.0)
    generator_energy_kwh: float = Field(ge=0.0)
    generator_fuel_total_l: float = Field(ge=0.0)
    generator_online_steps: int = Field(ge=0, le=STEPS_PER_DAY)
    generator_peak_utilization_fraction: float = Field(ge=0.0)

    battery_charged_kwh: float = Field(ge=0.0)
    battery_discharged_kwh: float = Field(ge=0.0)
    battery_loss_kwh: float = Field(ge=0.0)
    battery_soc_min_reached: float = Field(ge=0.0, le=1.0)
    battery_soc_max_reached: float = Field(ge=0.0, le=1.0)
    battery_soc_end_fraction: float = Field(ge=0.0, le=1.0)

    # Physical verification
    max_abs_balance_residual_kw: float = Field(ge=0.0)
    bus_overload_steps: int = Field(ge=0, le=STEPS_PER_DAY)
    shortage_steps: int = Field(ge=0, le=STEPS_PER_DAY)
    curtailment_steps: int = Field(ge=0, le=STEPS_PER_DAY)


class SimulationResult(BaseModel):
    """Structured deterministic output from a 24-hour (96-step) simulation run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    festival_id: str
    dispatch_mode: DispatchMode
    dt_hours: float = Field(default=DT_HOURS)
    steps: tuple[BusStepState, ...]
    zone_summaries: tuple[ZoneSimulationSummary, ...]
    load_summaries: tuple[LoadSimulationSummary, ...]
    kpis: SimulationKPIs
    provenance: ProvenanceMeta

    def to_dataframe(self) -> pd.DataFrame:
        """Convert the 96-step bus time series into a flat Pandas DataFrame."""
        rows = [
            step.model_dump(
                exclude={
                    "zone_demand_kw",
                    "zone_served_kw",
                    "zone_curtailed_kw",
                    "zone_unserved_kw",
                    "load_allocations",
                }
            )
            for step in self.steps
        ]
        return pd.DataFrame(rows)
