"""Validated schemas for FrostGrid crisis scenarios, vulnerable zones, and comparisons."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from frostgrid.core.constants import STEPS_PER_DAY
from frostgrid.core.enums import ZoneId
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.optimisation import BindingConstraintNote
from frostgrid.schemas.simulation import SimulationResult

ScenarioPresetId = Literal[
    "COLD_WAVE",
    "HEATER_SURGE",
    "GENERATOR_FAILURE",
    "BATTERY_REDUCTION",
    "SOLAR_REDUCTION",
    "COMPOUND_CRISIS",
    "CUSTOM",
]


class DisruptionWindow(BaseModel):
    """Half-open interval [start_step, end_step) over the 96-step simulation horizon."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start_step: int = Field(ge=0, lt=STEPS_PER_DAY)
    end_step: int = Field(gt=0, le=STEPS_PER_DAY)

    @model_validator(mode="after")
    def check_order(self) -> "DisruptionWindow":
        if self.start_step >= self.end_step:
            raise ValueError(
                f"start_step ({self.start_step}) must be strictly less than "
                f"end_step ({self.end_step})."
            )
        return self


class ScenarioSpec(BaseModel):
    """Composable disruption specification applied to a cloned FestivalConfig."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario_id: ScenarioPresetId
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)

    # 1. Extreme cold wave
    cold_wave_delta_c: float = Field(
        default=0.0,
        ge=-30.0,
        le=0.0,
        description="Ambient temperature shift (deg C, negative = colder).",
    )
    cold_wave_window: DisruptionWindow | None = None

    # 2. Increased heater utilisation
    heater_utilization_multiplier: float = Field(
        default=1.0,
        ge=1.0,
        le=2.5,
        description="Multiplier applied to heating-sensitive loads (1.0 = normal).",
    )
    heater_surge_window: DisruptionWindow | None = None

    # 3. Generator failure / derate
    generator_availability_factor: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Generator available capacity fraction during window (0.0 = full outage).",
    )
    generator_window: DisruptionWindow | None = None

    # 4. Battery capacity reduction
    battery_capacity_factor: float = Field(
        default=1.0,
        ge=0.1,
        le=1.0,
        description="Fraction of usable BESS kWh capacity remaining available.",
    )
    battery_power_factor: float = Field(
        default=1.0,
        ge=0.1,
        le=1.0,
        description="Fraction of max charge/discharge kW rating remaining available.",
    )

    # 5. Solar generation reduction
    solar_availability_factor: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Fraction of solar PV array output available during window.",
    )
    solar_cloud_cover_override: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional overcast cloud-cover override [0.0, 1.0].",
    )
    solar_window: DisruptionWindow | None = None

    # Reserve policy used in recovered (LP optimised) strategy
    reserve_buffer_kw: float = Field(
        default=10.0,
        ge=0.0,
        le=50.0,
        description="Safety headroom kept when sequencing priority load restoration.",
    )
    terminal_soc_target_fraction: float | None = Field(default=None, ge=0.0, le=1.0)


class VulnerableZoneAssessment(BaseModel):
    """Per-zone risk & impact summary for a disrupted simulation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    zone_id: ZoneId
    zone_code: str
    zone_name: str
    severity: Literal["CRITICAL", "HIGH", "MODERATE", "NOMINAL"]
    demand_kwh: float = Field(ge=0.0)
    unserved_kwh: float = Field(ge=0.0)
    critical_unserved_kwh: float = Field(ge=0.0)
    flexible_curtailed_kwh: float = Field(ge=0.0)
    peak_shortfall_kw: float = Field(ge=0.0)
    affected_load_ids: tuple[str, ...]
    vulnerability_reason: str


class RecoveryRequirements(BaseModel):
    """Quantified backup resources needed to eliminate disruption shortfalls."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    additional_backup_power_kw: float = Field(
        ge=0.0, description="Peak deficit requiring extra generation or shedding avoidance."
    )
    additional_storage_energy_kwh: float = Field(
        ge=0.0, description="Additional battery energy (adjusted for discharge efficiency) needed."
    )
    critical_deficit_kwh: float = Field(ge=0.0)
    essential_deficit_kwh: float = Field(ge=0.0)
    estimated_recovery_duration_minutes: int = Field(ge=0)
    recommended_actions: tuple[str, ...]


class RestorationEvent(BaseModel):
    """One priority-ordered load restoration step on the recovery timeline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    step: int = Field(ge=0, lt=STEPS_PER_DAY)
    hour_label: str
    load_id: str
    load_name: str
    zone_id: ZoneId
    priority_rank: int = Field(ge=1, le=4)
    criticality: str
    restored_kw: float = Field(ge=0.0)
    remaining_headroom_kw: float = Field(ge=0.0)
    rationale: str


class RecoveryTimeline(BaseModel):
    """Complete priority-based load restoration sequence after disruption."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    recovery_start_step: int = Field(ge=0, lt=STEPS_PER_DAY)
    recovery_start_label: str
    full_restoration_step: int | None = None
    full_restoration_label: str | None = None
    reserve_buffer_kw: float = Field(ge=0.0)
    events: tuple[RestorationEvent, ...]
    restored_critical_count: int = Field(ge=0)
    total_curtailed_or_shed_loads: int = Field(ge=0)
    summary_note: str


class StateComparisonRow(BaseModel):
    """Comparable KPI summary for Baseline, Disrupted, or Recovered operating state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state_label: Literal["BASELINE", "DISRUPTED", "RECOVERED"]
    dispatch_mode: str
    total_demand_kwh: float = Field(ge=0.0)
    peak_demand_kw: float = Field(ge=0.0)
    generator_energy_kwh: float = Field(ge=0.0)
    generator_fuel_l: float = Field(ge=0.0)
    pv_used_kwh: float = Field(ge=0.0)
    battery_soc_min_fraction: float = Field(ge=0.0, le=1.0)
    battery_soc_end_fraction: float = Field(ge=0.0, le=1.0)
    flexible_curtailment_kwh: float = Field(ge=0.0)
    essential_unserved_kwh: float = Field(ge=0.0)
    critical_unserved_kwh: float = Field(ge=0.0)
    total_unserved_kwh: float = Field(ge=0.0)
    critical_coverage_fraction: float = Field(ge=0.0, le=1.0)
    operating_cost_eur: float = Field(ge=0.0)
    total_objective_cost_eur: float = Field(ge=0.0)
    max_abs_balance_residual_kw: float = Field(ge=0.0)


class ScenarioRunResult(BaseModel):
    """Complete isolated result comparing Baseline, Disrupted, and Recovered states."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario: ScenarioSpec
    baseline_config_hash_before: str
    baseline_config_hash_after: str
    scenario_config_hash: str
    baseline_isolated: bool

    baseline_simulation: SimulationResult
    disrupted_simulation: SimulationResult
    recovered_simulation: SimulationResult
    recovered_status: Literal["OPTIMAL", "INFEASIBLE", "FAILED"]
    recovered_constraints_verified: bool
    lp_explanations: tuple[BindingConstraintNote, ...]

    vulnerable_zones: tuple[VulnerableZoneAssessment, ...]
    recovery_requirements: RecoveryRequirements
    recovery_timeline: RecoveryTimeline
    state_comparison: tuple[StateComparisonRow, StateComparisonRow, StateComparisonRow]
    provenance: ProvenanceMeta
