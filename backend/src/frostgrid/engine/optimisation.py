"""Constrained linear programming (LP) microgrid optimisation engine using SciPy HiGHS."""

from __future__ import annotations

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csc_matrix

from frostgrid.core.enums import DataProvenance, DispatchMode, LoadCriticality
from frostgrid.core.hashing import compute_deterministic_hash
from frostgrid.engine.simulation import run_simulation
from frostgrid.models.demand import evaluate_scheduled_demand
from frostgrid.models.generator import evaluate_generator_limits
from frostgrid.models.heating import evaluate_heating_demand
from frostgrid.models.solar import evaluate_solar_generation
from frostgrid.models.weather import evaluate_weather
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.optimisation import (
    BindingConstraintNote,
    ConstraintAudit,
    DispatchPlan,
    OptimisationCosts,
    OptimisationResult,
    StrategyComparison,
    StrategyMetrics,
)
from frostgrid.schemas.simulation import SimulationResult

_AUDIT_TOL: float = 1e-5


def evaluate_strategy_metrics(
    strategy_name: str,
    sim: SimulationResult,
    costs: OptimisationCosts,
    terminal_soc_target_fraction: float | None,
    usable_capacity_kwh: float,
) -> StrategyMetrics:
    """Compute apples-to-apples cost and resilience metrics from a SimulationResult."""
    kpis = sim.kpis
    bat_throughput_kwh = kpis.battery_charged_kwh + kpis.battery_discharged_kwh

    operating_cost = (
        kpis.generator_fuel_total_l * costs.fuel_price_per_l
        + bat_throughput_kwh * costs.battery_degradation_per_kwh
    )

    # Disaggregate discretionary vs flexible curtailment using load summaries
    disc_curt_kwh = sum(
        ls.flexible_curtailed_kwh
        for ls in sim.load_summaries
        if ls.criticality == LoadCriticality.DISCRETIONARY
    )
    flex_curt_kwh = sum(
        ls.flexible_curtailed_kwh
        for ls in sim.load_summaries
        if ls.criticality == LoadCriticality.FLEXIBLE
    )

    reserve_shortfall_kwh = 0.0
    if terminal_soc_target_fraction is not None:
        target_e = terminal_soc_target_fraction * usable_capacity_kwh
        end_e = kpis.battery_soc_end_fraction * usable_capacity_kwh
        reserve_shortfall_kwh = max(0.0, target_e - end_e)

    penalty_cost = (
        disc_curt_kwh * costs.discretionary_curtailment_cost_per_kwh
        + flex_curt_kwh * costs.flexible_curtailment_cost_per_kwh
        + kpis.essential_unserved_kwh * costs.essential_unserved_cost_per_kwh
        + kpis.critical_unserved_kwh * costs.critical_unserved_cost_per_kwh
        + kpis.pv_curtailment_kwh * costs.pv_curtailment_penalty_per_kwh
        + reserve_shortfall_kwh * costs.reserve_shortfall_cost_per_kwh
    )

    return StrategyMetrics(
        strategy_name=strategy_name,
        operating_cost_eur=operating_cost,
        total_objective_cost_eur=operating_cost + penalty_cost,
        generator_energy_kwh=kpis.generator_energy_kwh,
        generator_fuel_l=kpis.generator_fuel_total_l,
        battery_throughput_kwh=bat_throughput_kwh,
        battery_soc_end_fraction=kpis.battery_soc_end_fraction,
        flexible_curtailment_kwh=kpis.flexible_curtailment_kwh,
        essential_unserved_kwh=kpis.essential_unserved_kwh,
        critical_unserved_kwh=kpis.critical_unserved_kwh,
        total_unserved_kwh=kpis.total_unserved_kwh,
        critical_load_coverage_fraction=kpis.critical_service_fraction,
    )


def _pos_float(value: float) -> float:
    """Normalize IEEE-754 negative zero (-0.0) to canonical 0.0."""
    return 0.0 if value == 0.0 else float(value)


def _audit_lp_solution(
    config: FestivalConfig,
    demands: np.ndarray,  # (n_loads, T)
    gen_max: np.ndarray,  # (T,)
    pv_avail: np.ndarray,  # (T,)
    g: np.ndarray,
    pv: np.ndarray,
    ch: np.ndarray,
    dis: np.ndarray,
    e_end: np.ndarray,
    flex_curt: np.ndarray,  # (n_loads, T)
    unserved: np.ndarray,  # (n_loads, T)
) -> ConstraintAudit:
    """Independently verify every physical constraint on the solver output."""
    dt = config.dt_hours
    bat = config.battery
    total_dem = demands.sum(axis=0)
    total_flex = flex_curt.sum(axis=0)
    total_unsv = unserved.sum(axis=0)

    # 1. Power balance residual
    pb_res = np.abs((g + pv + dis + total_flex + total_unsv) - (total_dem + ch))
    max_pb = float(pb_res.max())

    # 2. Battery dynamics residual
    e_prev = np.empty_like(e_end)
    e_prev[0] = bat.soc_init_fraction * bat.usable_capacity_kwh
    e_prev[1:] = e_end[:-1]
    e_expected = e_prev + (bat.charge_efficiency * ch - dis / bat.discharge_efficiency) * dt
    max_bat_dyn = float(np.abs(e_end - e_expected).max())

    # 3. SOC bounds
    soc = e_end / bat.usable_capacity_kwh
    soc_viol = np.maximum(0.0, bat.soc_min_fraction - soc) + np.maximum(0.0, soc - bat.soc_max_fraction)
    max_soc_viol = float(soc_viol.max())

    # 4. Generator, PV, battery power, and bus throughput limits
    gen_viol = float(np.maximum(0.0, np.maximum(-g, g - gen_max)).max())
    pv_viol = float(np.maximum(0.0, np.maximum(-pv, pv - pv_avail)).max())
    bat_p_viol = float(
        max(
            np.maximum(0.0, np.maximum(-ch, ch - bat.max_charge_kw)).max(),
            np.maximum(0.0, np.maximum(-dis, dis - bat.max_discharge_kw)).max(),
        )
    )
    supply_bus = g + pv + dis
    demand_bus = total_dem - total_flex - total_unsv + ch
    bus_viol = float(
        max(
            np.maximum(0.0, supply_bus - config.bus.max_throughput_kw).max(),
            np.maximum(0.0, demand_bus - config.bus.max_throughput_kw).max(),
        )
    )

    # 5. Simultaneous charge/discharge check
    prod = ch * dis
    max_prod = float(prod.max())
    sim_steps = int(np.sum(prod > _AUDIT_TOL))

    # 6. Critical load unserved total
    crit_mask = np.array(
        [ld.criticality == LoadCriticality.CRITICAL for ld in config.loads],
        dtype=bool,
    )
    crit_unsv_kwh = float(unserved[crit_mask].sum() * dt)

    all_passed = (
        max_pb <= _AUDIT_TOL
        and max_bat_dyn <= _AUDIT_TOL
        and max_soc_viol <= _AUDIT_TOL
        and gen_viol <= _AUDIT_TOL
        and pv_viol <= _AUDIT_TOL
        and bat_p_viol <= _AUDIT_TOL
        and bus_viol <= _AUDIT_TOL
        and sim_steps == 0
    )

    return ConstraintAudit(
        all_passed=all_passed,
        max_power_balance_residual_kw=_pos_float(max_pb),
        max_battery_dynamics_residual_kwh=_pos_float(max_bat_dyn),
        max_soc_violation_fraction=_pos_float(max_soc_viol),
        max_generator_limit_violation_kw=_pos_float(gen_viol),
        max_pv_limit_violation_kw=_pos_float(pv_viol),
        max_battery_power_violation_kw=_pos_float(bat_p_viol),
        max_bus_limit_violation_kw=_pos_float(bus_viol),
        max_simultaneous_ch_dis_product_kw2=_pos_float(max_prod),
        simultaneous_ch_dis_steps=sim_steps,
        critical_load_unserved_kwh=_pos_float(crit_unsv_kwh),
    )


def _extract_explanations(
    config: FestivalConfig,
    gen_max: np.ndarray,
    pv_avail: np.ndarray,
    sim: SimulationResult,
) -> tuple[BindingConstraintNote, ...]:
    """Identify active constraints and produce human-readable explanations."""
    notes: list[BindingConstraintNote] = []
    bat = config.battery
    steps = sim.steps

    gen_bound_steps = [
        s for idx, s in enumerate(steps) if gen_max[idx] > 1e-6 and s.generator_output_kw >= gen_max[idx] - 1e-3
    ]
    if gen_bound_steps:
        notes.append(
            BindingConstraintNote(
                category="GENERATOR_LIMIT",
                step_count=len(gen_bound_steps),
                peak_or_total_value=max(s.generator_output_kw for s in gen_bound_steps),
                unit="kW",
                explanation=(
                    f"Generator operated at its available capacity limit during "
                    f"{len(gen_bound_steps)} intervals (up to "
                    f"{max(s.generator_output_kw for s in gen_bound_steps):.1f} kW)."
                ),
            )
        )

    soc_floor_steps = [
        s for s in steps if s.battery_soc_end_fraction <= bat.soc_min_fraction + 1e-3
    ]
    if soc_floor_steps:
        notes.append(
            BindingConstraintNote(
                category="BATTERY_SOC_FLOOR",
                step_count=len(soc_floor_steps),
                peak_or_total_value=bat.soc_min_fraction * 100.0,
                unit="%",
                explanation=(
                    f"Battery hit its minimum SOC floor ({bat.soc_min_fraction * 100:.0f}%) "
                    f"in {len(soc_floor_steps)} intervals, capping further discharge."
                ),
            )
        )

    soc_ceil_steps = [
        s for s in steps if s.battery_soc_end_fraction >= bat.soc_max_fraction - 1e-3
    ]
    if soc_ceil_steps:
        notes.append(
            BindingConstraintNote(
                category="BATTERY_SOC_CEILING",
                step_count=len(soc_ceil_steps),
                peak_or_total_value=bat.soc_max_fraction * 100.0,
                unit="%",
                explanation=(
                    f"Battery reached its maximum SOC ceiling ({bat.soc_max_fraction * 100:.0f}%) "
                    f"in {len(soc_ceil_steps)} intervals."
                ),
            )
        )

    # Pre-charging detected when battery charges while generator runs and PV is insufficient
    precharge_steps = [
        s
        for idx, s in enumerate(steps)
        if s.battery_charge_kw > 0.5 and s.generator_output_kw > 0.5 and pv_avail[idx] < s.total_demand_kw
    ]
    if precharge_steps:
        precharge_kwh = sum(s.battery_charge_kw for s in precharge_steps) * config.dt_hours
        notes.append(
            BindingConstraintNote(
                category="PRE_CHARGING",
                step_count=len(precharge_steps),
                peak_or_total_value=precharge_kwh,
                unit="kWh",
                explanation=(
                    f"Optimiser pre-charged {precharge_kwh:.1f} kWh using generator headroom "
                    f"across {len(precharge_steps)} intervals to protect later demand or reserve."
                ),
            )
        )

    if sim.kpis.flexible_curtailment_kwh > 1e-4:
        notes.append(
            BindingConstraintNote(
                category="FLEXIBLE_CURTAILMENT",
                step_count=sim.kpis.curtailment_steps,
                peak_or_total_value=sim.kpis.flexible_curtailment_kwh,
                unit="kWh",
                explanation=(
                    f"Curtailed {sim.kpis.flexible_curtailment_kwh:.1f} kWh of "
                    "discretionary/flexible load across "
                    f"{sim.kpis.curtailment_steps} intervals to shield higher-priority loads."
                ),
            )
        )

    if sim.kpis.critical_unserved_kwh > 1e-4:
        notes.append(
            BindingConstraintNote(
                category="CRITICAL_SHORTFALL",
                step_count=sum(1 for s in steps if s.critical_unserved_kw > 1e-4),
                peak_or_total_value=sim.kpis.critical_unserved_kwh,
                unit="kWh",
                explanation=(
                    f"Physical supply deficit forced {sim.kpis.critical_unserved_kwh:.2f} kWh of "
                    "CRITICAL load unserved. Increase storage, add backup generation, or stagger "
                    "festival heating/cooking demand."
                ),
            )
        )

    return tuple(notes)


def optimise_dispatch(
    config: FestivalConfig,
    costs: OptimisationCosts | None = None,
    strict_critical_protection: bool = False,
    terminal_soc_target_fraction: float | None = None,
    include_baseline_comparison: bool = True,
) -> OptimisationResult:
    """Solve the 24-hour (96-step) constrained microgrid dispatch LP via SciPy HiGHS.

    Decision variables (all continuous, non-negative unless noted):
        g[t]          : generator output (kW)
        pv[t]         : utilised solar PV output (kW)
        ch[t]         : battery charging power (kW)
        dis[t]        : battery discharging power (kW)
        E[t]          : battery energy at end of step t (kWh)
        red[t, l]     : load reduction (kW) for load l; maps to flex_curt for
                        FLEXIBLE/DISCRETIONARY loads and unserved for ESSENTIAL/CRITICAL
        e_short       : optional terminal SOC reserve shortfall (kWh)
    """
    cost_spec = costs or OptimisationCosts()
    t_steps = config.steps
    dt = config.dt_hours
    n_loads = len(config.loads)
    bat = config.battery

    if terminal_soc_target_fraction is not None and not (
        bat.soc_min_fraction <= terminal_soc_target_fraction <= bat.soc_max_fraction
    ):
        raise ValueError(
            f"terminal_soc_target_fraction ({terminal_soc_target_fraction}) must lie within "
            f"[{bat.soc_min_fraction}, {bat.soc_max_fraction}]."
        )

    # Evaluate physical boundary series from the exact same Stage 3 models
    weather_out = evaluate_weather(config.weather)
    heating_out = evaluate_heating_demand(
        config.loads, weather_out, config.occupancy.occupancy_fraction
    )
    demand_out = evaluate_scheduled_demand(
        config.loads, weather_out, config.occupancy.occupancy_fraction, heating_out
    )
    solar_out = evaluate_solar_generation(config.solar_pv, weather_out)
    gen_limits = evaluate_generator_limits(config.generator)

    demands = demand_out.total_per_load_kw  # shape: (n_loads, T)
    total_demand = demand_out.total_demand_kw  # shape: (T,)
    gen_max = gen_limits.max_available_kw  # shape: (T,)
    pv_avail = solar_out.available_ac_kw  # shape: (T,)

    # Variable index offsets
    off_g = 0
    off_pv = off_g + t_steps
    off_ch = off_pv + t_steps
    off_dis = off_ch + t_steps
    off_e = off_dis + t_steps
    off_red = off_e + t_steps  # (n_loads * T), index = off_red + t * n_loads + l
    off_eshort = off_red + n_loads * t_steps
    n_vars = off_eshort + 1

    # Objective vector c
    c = np.zeros(n_vars, dtype=np.float64)
    c[off_g:off_pv] = cost_spec.fuel_price_per_l * config.generator.fuel_rate_l_per_kwh * dt
    # Small negative reward for using PV == penalising PV curtailment
    c[off_pv:off_ch] = -cost_spec.pv_curtailment_penalty_per_kwh * dt
    c[off_ch:off_dis] = cost_spec.battery_degradation_per_kwh * dt
    c[off_dis:off_e] = cost_spec.battery_degradation_per_kwh * dt

    tier_cost_per_kwh = {
        LoadCriticality.DISCRETIONARY: cost_spec.discretionary_curtailment_cost_per_kwh,
        LoadCriticality.FLEXIBLE: cost_spec.flexible_curtailment_cost_per_kwh,
        LoadCriticality.ESSENTIAL: cost_spec.essential_unserved_cost_per_kwh,
        LoadCriticality.CRITICAL: cost_spec.critical_unserved_cost_per_kwh,
    }
    for t in range(t_steps):
        for ld_idx, load in enumerate(config.loads):
            # Prefer shedding sheddable=True loads before sheddable=False loads in the same tier.
            protection_factor = 1.0 if load.sheddable else 5.0
            c[off_red + t * n_loads + ld_idx] = (
                tier_cost_per_kwh[load.criticality] * protection_factor * dt
            )

    c[off_eshort] = cost_spec.reserve_shortfall_cost_per_kwh

    # Variable bounds
    bounds: list[tuple[float, float]] = [(0.0, 0.0)] * n_vars
    e_min = bat.soc_min_fraction * bat.usable_capacity_kwh
    e_max = bat.soc_max_fraction * bat.usable_capacity_kwh
    e_init = bat.soc_init_fraction * bat.usable_capacity_kwh

    for t in range(t_steps):
        bounds[off_g + t] = (0.0, float(gen_max[t]))
        bounds[off_pv + t] = (0.0, float(pv_avail[t]))
        bounds[off_ch + t] = (0.0, float(bat.max_charge_kw))
        bounds[off_dis + t] = (0.0, float(bat.max_discharge_kw))
        bounds[off_e + t] = (float(e_min), float(e_max))
        for ld_idx, load in enumerate(config.loads):
            var_idx = off_red + t * n_loads + ld_idx
            if strict_critical_protection and load.criticality == LoadCriticality.CRITICAL:
                bounds[var_idx] = (0.0, 0.0)
            else:
                bounds[var_idx] = (0.0, float(demands[ld_idx, t]))

    bounds[off_eshort] = (0.0, float(bat.usable_capacity_kwh))

    # Equality constraints: A_eq @ x == b_eq
    # Rows 0..T-1: Power balance at every step t
    # Rows T..2T-1: Battery SOC energy transition at every step t
    eq_rows: list[int] = []
    eq_cols: list[int] = []
    eq_vals: list[float] = []
    b_eq = np.zeros(2 * t_steps, dtype=np.float64)

    for t in range(t_steps):
        # Power balance: g[t] + pv[t] + dis[t] - ch[t] + sum(red[t, l]) == total_demand[t]
        eq_rows.extend([t, t, t, t])
        eq_cols.extend([off_g + t, off_pv + t, off_dis + t, off_ch + t])
        eq_vals.extend([1.0, 1.0, 1.0, -1.0])
        for ld_idx in range(n_loads):
            eq_rows.append(t)
            eq_cols.append(off_red + t * n_loads + ld_idx)
            eq_vals.append(1.0)
        b_eq[t] = float(total_demand[t])

        # Battery energy dynamics: E[t] - E[t-1] - eta_ch*dt*ch[t] + (dt/eta_dis)*dis[t] == 0
        r = t_steps + t
        eq_rows.extend([r, r, r])
        eq_cols.extend([off_e + t, off_ch + t, off_dis + t])
        eq_vals.extend([1.0, -bat.charge_efficiency * dt, dt / bat.discharge_efficiency])
        if t == 0:
            b_eq[r] = float(e_init)
        else:
            eq_rows.append(r)
            eq_cols.append(off_e + t - 1)
            eq_vals.append(-1.0)
            b_eq[r] = 0.0

    a_eq = csc_matrix((eq_vals, (eq_rows, eq_cols)), shape=(2 * t_steps, n_vars))

    # Inequality constraints: A_ub @ x <= b_ub
    # Rows 0..T-1: Supply-to-bus <= max_throughput_kw
    # Rows T..2T-1: Demand-from-bus <= max_throughput_kw
    # Optional Row 2T: -E[T-1] - e_short <= -E_target
    ub_rows: list[int] = []
    ub_cols: list[int] = []
    ub_vals: list[float] = []
    n_ub = 2 * t_steps + (1 if terminal_soc_target_fraction is not None else 0)
    b_ub = np.zeros(n_ub, dtype=np.float64)

    for t in range(t_steps):
        # g + pv + dis <= bus_max
        ub_rows.extend([t, t, t])
        ub_cols.extend([off_g + t, off_pv + t, off_dis + t])
        ub_vals.extend([1.0, 1.0, 1.0])
        b_ub[t] = float(config.bus.max_throughput_kw)

        # sum(D) - sum(red) + ch <= bus_max  =>  ch - sum(red) <= bus_max - sum(D)
        r = t_steps + t
        ub_rows.append(r)
        ub_cols.append(off_ch + t)
        ub_vals.append(1.0)
        for ld_idx in range(n_loads):
            ub_rows.append(r)
            ub_cols.append(off_red + t * n_loads + ld_idx)
            ub_vals.append(-1.0)
        b_ub[r] = float(config.bus.max_throughput_kw - total_demand[t])

    if terminal_soc_target_fraction is not None:
        target_e = terminal_soc_target_fraction * bat.usable_capacity_kwh
        r = 2 * t_steps
        ub_rows.extend([r, r])
        ub_cols.extend([off_e + t_steps - 1, off_eshort])
        ub_vals.extend([-1.0, -1.0])
        b_ub[r] = float(-target_e)

    a_ub = csc_matrix((ub_vals, (ub_rows, ub_cols)), shape=(n_ub, n_vars))

    # Solve with HiGHS (deterministic simplex/IPM linear programming solver)
    res = linprog(
        c=c,
        A_ub=a_ub,
        b_ub=b_ub,
        A_eq=a_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )

    input_hash = config.provenance.input_hash or compute_deterministic_hash(config)
    provenance = ProvenanceMeta(
        classification=DataProvenance.SIMULATED_RESULT,
        is_synthetic=config.provenance.is_synthetic,
        source_note=(
            f"SciPy HiGHS LP dispatch optimisation for '{config.festival_id}' "
            "(continuous active-power LP; no binary generator commitment)."
        ),
        input_hash=input_hash,
    )

    if not res.success or res.x is None:
        status = "INFEASIBLE" if res.status == 2 else "FAILED"
        reason = (
            "No physically feasible dispatch satisfies all constraints "
            "(likely strict_critical_protection=True exceeded available generator, PV, and "
            "battery energy)."
            if status == "INFEASIBLE"
            else f"Solver failed: {res.message}"
        )
        return OptimisationResult(
            festival_id=config.festival_id,
            status=status,
            constraints_verified=False,
            strict_critical_protection=strict_critical_protection,
            terminal_soc_target_fraction=terminal_soc_target_fraction,
            solver_status_code=int(res.status),
            solver_message=str(res.message),
            costs_used=cost_spec,
            explanations=(
                BindingConstraintNote(
                    category="INFEASIBILITY",
                    step_count=0,
                    peak_or_total_value=0.0,
                    unit="kWh",
                    explanation=reason,
                ),
            ),
            provenance=provenance,
        )

    # Extract & cleanly clip negligible floating-point noise
    x = res.x
    g = np.maximum(0.0, x[off_g:off_pv])
    pv = np.maximum(0.0, x[off_pv:off_ch])
    ch = np.maximum(0.0, x[off_ch:off_dis])
    dis = np.maximum(0.0, x[off_dis:off_e])
    e_end = x[off_e:off_red]
    red = np.maximum(0.0, x[off_red:off_eshort].reshape(t_steps, n_loads).T)  # (n_loads, T)
    e_short = max(0.0, float(x[off_eshort]))

    # Separate flexible curtailment vs unserved load strictly by criticality tier
    flex_curt = np.zeros_like(red)
    unserved = np.zeros_like(red)
    for ld_idx, load in enumerate(config.loads):
        if load.criticality in (LoadCriticality.DISCRETIONARY, LoadCriticality.FLEXIBLE):
            flex_curt[ld_idx] = red[ld_idx]
        else:
            unserved[ld_idx] = red[ld_idx]

    # Independent constraint audit — NEVER claim success if any check fails
    audit = _audit_lp_solution(
        config=config,
        demands=demands,
        gen_max=gen_max,
        pv_avail=pv_avail,
        g=g,
        pv=pv,
        ch=ch,
        dis=dis,
        e_end=e_end,
        flex_curt=flex_curt,
        unserved=unserved,
    )

    if not audit.all_passed:
        return OptimisationResult(
            festival_id=config.festival_id,
            status="FAILED",
            constraints_verified=False,
            strict_critical_protection=strict_critical_protection,
            terminal_soc_target_fraction=terminal_soc_target_fraction,
            solver_status_code=int(res.status),
            solver_message="Post-solve constraint audit detected a physical violation.",
            costs_used=cost_spec,
            audit=audit,
            explanations=(
                BindingConstraintNote(
                    category="INFEASIBILITY",
                    step_count=0,
                    peak_or_total_value=audit.max_power_balance_residual_kw,
                    unit="kW",
                    explanation=(
                        "Optimiser solution failed independent constraint verification and "
                        "cannot be reported as optimal."
                    ),
                ),
            ),
            provenance=provenance,
        )

    plan = DispatchPlan(
        dt_hours=dt,
        steps=t_steps,
        generator_output_kw=tuple(float(v) for v in g),
        pv_used_kw=tuple(float(v) for v in pv),
        battery_charge_kw=tuple(float(v) for v in ch),
        battery_discharge_kw=tuple(float(v) for v in dis),
        battery_energy_end_kwh=tuple(float(v) for v in e_end),
        load_ids=tuple(ld.load_id for ld in config.loads),
        flex_curtailment_kw_by_step=tuple(
            tuple(float(flex_curt[ld_idx, t]) for ld_idx in range(n_loads))
            for t in range(t_steps)
        ),
        unserved_kw_by_step=tuple(
            tuple(float(unserved[ld_idx, t]) for ld_idx in range(n_loads))
            for t in range(t_steps)
        ),
        terminal_reserve_shortfall_kwh=e_short,
    )

    opt_sim = run_simulation(config, dispatch_mode=DispatchMode.OPTIMISED_LP, dispatch_plan=plan)
    explanations = _extract_explanations(config, gen_max, pv_avail, opt_sim)

    comparison: StrategyComparison | None = None
    if include_baseline_comparison:
        base_sim = run_simulation(config, dispatch_mode=DispatchMode.RULE_BASED)
        base_m = evaluate_strategy_metrics(
            "RULE_BASED",
            base_sim,
            cost_spec,
            terminal_soc_target_fraction,
            bat.usable_capacity_kwh,
        )
        opt_m = evaluate_strategy_metrics(
            "OPTIMISED_LP",
            opt_sim,
            cost_spec,
            terminal_soc_target_fraction,
            bat.usable_capacity_kwh,
        )
        obj_delta = opt_m.total_objective_cost_eur - base_m.total_objective_cost_eur
        crit_delta = opt_m.critical_load_coverage_fraction - base_m.critical_load_coverage_fraction
        summary = (
            f"Objective cost delta: {obj_delta:+.2f} EUR "
            f"(operating cost delta: {opt_m.operating_cost_eur - base_m.operating_cost_eur:+.2f} EUR); "
            f"critical coverage: {base_m.critical_load_coverage_fraction * 100:.1f}% -> "
            f"{opt_m.critical_load_coverage_fraction * 100:.1f}% "
            f"(unserved delta: {opt_m.total_unserved_kwh - base_m.total_unserved_kwh:+.2f} kWh)."
        )
        comparison = StrategyComparison(
            baseline=base_m,
            optimised=opt_m,
            operating_cost_delta_eur=opt_m.operating_cost_eur - base_m.operating_cost_eur,
            total_objective_cost_delta_eur=obj_delta,
            generator_energy_delta_kwh=opt_m.generator_energy_kwh - base_m.generator_energy_kwh,
            battery_throughput_delta_kwh=opt_m.battery_throughput_kwh - base_m.battery_throughput_kwh,
            unserved_energy_delta_kwh=opt_m.total_unserved_kwh - base_m.total_unserved_kwh,
            critical_coverage_delta_fraction=crit_delta,
            flexible_curtailment_delta_kwh=(
                opt_m.flexible_curtailment_kwh - base_m.flexible_curtailment_kwh
            ),
            summary_note=summary,
        )

    # Shift objective constant for pv_avail (since we minimised -c_pv * pv_used)
    pv_offset = float(pv_avail.sum() * dt * cost_spec.pv_curtailment_penalty_per_kwh)

    return OptimisationResult(
        festival_id=config.festival_id,
        status="OPTIMAL",
        constraints_verified=True,
        strict_critical_protection=strict_critical_protection,
        terminal_soc_target_fraction=terminal_soc_target_fraction,
        solver_status_code=int(res.status),
        solver_message=str(res.message),
        objective_value=float(res.fun) + pv_offset,
        costs_used=cost_spec,
        dispatch_plan=plan,
        simulation_result=opt_sim,
        audit=audit,
        explanations=explanations,
        comparison=comparison,
        provenance=provenance,
    )
