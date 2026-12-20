"""Validated schemas for FrostGrid's SciPy LP constrained optimisation engine."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from frostgrid.core.constants import DT_HOURS, STEPS_PER_DAY
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.simulation import SimulationResult


class OptimisationCosts(BaseModel):
    """Transparent synthetic cost weights for the LP objective function.

    All monetary values are synthetic cost-equivalent units per L or per kWh
    (used for relative engineering trade-offs, not real-world market quotes).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    fuel_price_per_l: float = Field(default=1.80, ge=0.0)
    battery_degradation_per_kwh: float = Field(
        default=0.04,
        ge=0.0,
        description="Wear cost per kWh charged or discharged; discourages cycling & overlap.",
    )
    pv_curtailment_penalty_per_kwh: float = Field(default=0.01, ge=0.0)
    discretionary_curtailment_cost_per_kwh: float = Field(default=1.50, gt=0.0)
    flexible_curtailment_cost_per_kwh: float = Field(default=15.0, gt=0.0)
    essential_unserved_cost_per_kwh: float = Field(default=150.0, gt=0.0)
    critical_unserved_cost_per_kwh: float = Field(default=1500.0, gt=0.0)
    reserve_shortfall_cost_per_kwh: float = Field(default=0.80, ge=0.0)


class DispatchPlan(BaseModel):
    """96-step optimal active-power dispatch returned by the HiGHS LP solver."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dt_hours: float = Field(default=DT_HOURS)
    steps: int = Field(default=STEPS_PER_DAY)
    generator_output_kw: tuple[float, ...]
    pv_used_kw: tuple[float, ...]
    battery_charge_kw: tuple[float, ...]
    battery_discharge_kw: tuple[float, ...]
    battery_energy_end_kwh: tuple[float, ...]
    load_ids: tuple[str, ...]
    # Shape serialized as list-of-96-steps x n_loads
    flex_curtailment_kw_by_step: tuple[tuple[float, ...], ...]
    unserved_kw_by_step: tuple[tuple[float, ...], ...]
    terminal_reserve_shortfall_kwh: float = Field(ge=0.0)


class ConstraintAudit(BaseModel):
    """Independent post-solve verification of every physical LP constraint."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    all_passed: bool
    max_power_balance_residual_kw: float = Field(ge=0.0)
    max_battery_dynamics_residual_kwh: float = Field(ge=0.0)
    max_soc_violation_fraction: float = Field(ge=0.0)
    max_generator_limit_violation_kw: float = Field(ge=0.0)
    max_pv_limit_violation_kw: float = Field(ge=0.0)
    max_battery_power_violation_kw: float = Field(ge=0.0)
    max_bus_limit_violation_kw: float = Field(ge=0.0)
    max_simultaneous_ch_dis_product_kw2: float = Field(ge=0.0)
    simultaneous_ch_dis_steps: int = Field(ge=0)
    critical_load_unserved_kwh: float = Field(ge=0.0)


class BindingConstraintNote(BaseModel):
    """Human-readable explanation of an active/binding operational constraint."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category: Literal[
        "GENERATOR_LIMIT",
        "BATTERY_SOC_FLOOR",
        "BATTERY_SOC_CEILING",
        "BATTERY_POWER_LIMIT",
        "PRE_CHARGING",
        "FLEXIBLE_CURTAILMENT",
        "CRITICAL_SHORTFALL",
        "INFEASIBILITY",
    ]
    step_count: int = Field(ge=0)
    peak_or_total_value: float
    unit: str
    explanation: str


class StrategyMetrics(BaseModel):
    """Comparable KPI snapshot for evaluating baseline vs optimised dispatch."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    strategy_name: str
    operating_cost_eur: float = Field(
        ge=0.0, description="Direct fuel + battery degradation cost (excludes shortage penalties)."
    )
    total_objective_cost_eur: float = Field(
        ge=0.0, description="Operating cost plus curtailment, unserved, and reserve penalties."
    )
    generator_energy_kwh: float = Field(ge=0.0)
    generator_fuel_l: float = Field(ge=0.0)
    battery_throughput_kwh: float = Field(ge=0.0, description="Total charged + discharged kWh.")
    battery_soc_end_fraction: float = Field(ge=0.0, le=1.0)
    flexible_curtailment_kwh: float = Field(ge=0.0)
    essential_unserved_kwh: float = Field(ge=0.0)
    critical_unserved_kwh: float = Field(ge=0.0)
    total_unserved_kwh: float = Field(ge=0.0)
    critical_load_coverage_fraction: float = Field(ge=0.0, le=1.0)


class StrategyComparison(BaseModel):
    """Side-by-side baseline (RULE_BASED) vs optimised (OPTIMISED_LP) comparison."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    baseline: StrategyMetrics
    optimised: StrategyMetrics
    operating_cost_delta_eur: float
    total_objective_cost_delta_eur: float
    generator_energy_delta_kwh: float
    battery_throughput_delta_kwh: float
    unserved_energy_delta_kwh: float
    critical_coverage_delta_fraction: float
    flexible_curtailment_delta_kwh: float
    summary_note: str


class OptimisationResult(BaseModel):
    """Complete result returned by FrostGrid's SciPy HiGHS LP optimisation engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    festival_id: str
    status: Literal["OPTIMAL", "INFEASIBLE", "FAILED"]
    constraints_verified: bool
    strict_critical_protection: bool
    terminal_soc_target_fraction: float | None = None
    solver_name: str = "scipy.optimize.linprog (HiGHS)"
    solver_status_code: int
    solver_message: str
    objective_value: float | None = None
    costs_used: OptimisationCosts
    dispatch_plan: DispatchPlan | None = None
    simulation_result: SimulationResult | None = None
    audit: ConstraintAudit | None = None
    explanations: tuple[BindingConstraintNote, ...] = ()
    comparison: StrategyComparison | None = None
    provenance: ProvenanceMeta
