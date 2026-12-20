"""Isolated crisis scenario engine with 6 predefined winter-festival stress tests."""

from __future__ import annotations

from frostgrid.core.enums import DataProvenance, DispatchMode
from frostgrid.core.hashing import compute_deterministic_hash
from frostgrid.engine.optimisation import evaluate_strategy_metrics, optimise_dispatch
from frostgrid.engine.recovery import (
    assess_vulnerable_zones,
    build_recovery_timeline,
    compute_recovery_requirements,
)
from frostgrid.engine.simulation import run_simulation
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.optimisation import OptimisationCosts
from frostgrid.schemas.scenario import (
    DisruptionWindow,
    ScenarioRunResult,
    ScenarioSpec,
    StateComparisonRow,
)
from frostgrid.schemas.simulation import SimulationResult


def get_scenario_presets() -> tuple[ScenarioSpec, ...]:
    """Return the 6 canonical FrostGrid winter-festival crisis presets."""
    return (
        ScenarioSpec(
            scenario_id="COLD_WAVE",
            name="Extreme Cold Wave",
            description="Sharp -12 deg C ambient temperature drop from 14:00 to 24:00 driving electric heating surge.",
            cold_wave_delta_c=-12.0,
            cold_wave_window=DisruptionWindow(start_step=56, end_step=96),
            reserve_buffer_kw=10.0,
        ),
        ScenarioSpec(
            scenario_id="HEATER_SURGE",
            name="Increased Heater Utilisation",
            description="1.75x thermal sensitivity surge across warming tents and stalls during 15:00-22:30 peak.",
            heater_utilization_multiplier=1.75,
            heater_surge_window=DisruptionWindow(start_step=60, end_step=90),
            reserve_buffer_kw=10.0,
        ),
        ScenarioSpec(
            scenario_id="GENERATOR_FAILURE",
            name="Primary Generator Failure",
            description="Complete primary generator outage during evening peak (17:00-22:00, steps 68-88).",
            generator_availability_factor=0.0,
            generator_window=DisruptionWindow(start_step=68, end_step=88),
            reserve_buffer_kw=10.0,
        ),
        ScenarioSpec(
            scenario_id="BATTERY_REDUCTION",
            name="Battery Capacity Reduction",
            description="Severe cold-soak / module fault leaving 35% usable kWh capacity and 50% power rating.",
            battery_capacity_factor=0.35,
            battery_power_factor=0.50,
            reserve_buffer_kw=10.0,
        ),
        ScenarioSpec(
            scenario_id="SOLAR_REDUCTION",
            name="Solar Generation Reduction",
            description="Heavy winter storm overcast (95% cloud cover) and 85% PV snow-soiling loss (08:00-17:00).",
            solar_availability_factor=0.15,
            solar_cloud_cover_override=0.95,
            solar_window=DisruptionWindow(start_step=32, end_step=68),
            reserve_buffer_kw=10.0,
        ),
        ScenarioSpec(
            scenario_id="COMPOUND_CRISIS",
            name="Compound Simultaneous Crisis",
            description="Simultaneous -9 deg C cold wave, 1.4x heater surge, 55% generator derate, 60% BESS capacity, and storm cloud cover.",
            cold_wave_delta_c=-9.0,
            cold_wave_window=DisruptionWindow(start_step=56, end_step=96),
            heater_utilization_multiplier=1.40,
            heater_surge_window=DisruptionWindow(start_step=60, end_step=90),
            generator_availability_factor=0.55,
            generator_window=DisruptionWindow(start_step=66, end_step=86),
            battery_capacity_factor=0.60,
            battery_power_factor=0.75,
            solar_availability_factor=0.25,
            solar_cloud_cover_override=0.92,
            solar_window=DisruptionWindow(start_step=32, end_step=68),
            reserve_buffer_kw=8.0,
        ),
    )


def apply_scenario(baseline: FestivalConfig, spec: ScenarioSpec) -> FestivalConfig:
    """Return a deeply isolated FestivalConfig clone modified by ScenarioSpec.

    The input baseline configuration is NEVER mutated.
    """
    cloned = baseline.model_copy(deep=True)

    # 1. Weather overrides: cold wave & overcast cloud cover
    temps = list(cloned.weather.ambient_temp_c)
    clouds = list(cloned.weather.cloud_cover_fraction)

    if spec.cold_wave_delta_c < 0.0 and spec.cold_wave_window is not None:
        for i in range(spec.cold_wave_window.start_step, spec.cold_wave_window.end_step):
            temps[i] = max(-40.0, min(45.0, temps[i] + spec.cold_wave_delta_c))

    if spec.solar_cloud_cover_override is not None and spec.solar_window is not None:
        for i in range(spec.solar_window.start_step, spec.solar_window.end_step):
            clouds[i] = spec.solar_cloud_cover_override

    new_weather = cloned.weather.model_copy(
        update={
            "ambient_temp_c": tuple(temps),
            "cloud_cover_fraction": tuple(clouds),
        }
    )

    # 2. Heater utilisation surge on temperature-sensitive loads (scoped strictly to surge window)
    new_loads = []
    for ld in cloned.loads:
        if (
            spec.heater_utilization_multiplier > 1.0
            and spec.heater_surge_window is not None
            and ld.temp_sensitivity_kw_per_c > 0.0
        ):
            sched = list(ld.active_schedule_fraction)
            temp_mult = (
                list(ld.temp_sensitivity_multiplier_series)
                if ld.temp_sensitivity_multiplier_series is not None
                else [1.0] * len(sched)
            )
            for i in range(spec.heater_surge_window.start_step, spec.heater_surge_window.end_step):
                sched[i] = min(1.0, sched[i] * spec.heater_utilization_multiplier)
                temp_mult[i] = min(5.0, temp_mult[i] * spec.heater_utilization_multiplier)
            new_loads.append(
                ld.model_copy(
                    update={
                        "active_schedule_fraction": tuple(sched),
                        "temp_sensitivity_multiplier_series": tuple(temp_mult),
                    }
                )
            )
        else:
            new_loads.append(ld)

    # 3. Generator failure / derate window
    gen_avail = list(cloned.generator.availability_mask)
    if spec.generator_window is not None:
        for i in range(spec.generator_window.start_step, spec.generator_window.end_step):
            gen_avail[i] = min(gen_avail[i], spec.generator_availability_factor)
    new_generator = cloned.generator.model_copy(update={"availability_mask": tuple(gen_avail)})

    # 4. Battery capacity & power rating reduction
    new_battery = cloned.battery.model_copy(
        update={
            "usable_capacity_kwh": cloned.battery.usable_capacity_kwh * spec.battery_capacity_factor,
            "max_charge_kw": cloned.battery.max_charge_kw * spec.battery_power_factor,
            "max_discharge_kw": cloned.battery.max_discharge_kw * spec.battery_power_factor,
        }
    )

    # 5. Solar PV availability reduction
    pv_avail = list(cloned.solar_pv.availability_mask)
    if spec.solar_window is not None:
        for i in range(spec.solar_window.start_step, spec.solar_window.end_step):
            pv_avail[i] = min(pv_avail[i], spec.solar_availability_factor)
    new_solar = cloned.solar_pv.model_copy(update={"availability_mask": tuple(pv_avail)})

    scenario_cfg = cloned.model_copy(
        update={
            "weather": new_weather,
            "loads": tuple(new_loads),
            "generator": new_generator,
            "battery": new_battery,
            "solar_pv": new_solar,
            "provenance": cloned.provenance.model_copy(
                update={
                    "source_note": (
                        f"Isolated scenario clone '{spec.scenario_id}' derived from "
                        f"'{baseline.festival_id}' without mutating baseline."
                    )
                }
            ),
        }
    )
    return scenario_cfg.with_input_hash()


def _to_comparison_row(
    label: str,
    sim: SimulationResult,
    costs: OptimisationCosts,
    terminal_soc_target: float | None,
    usable_capacity_kwh: float,
) -> StateComparisonRow:
    m = evaluate_strategy_metrics(label, sim, costs, terminal_soc_target, usable_capacity_kwh)
    k = sim.kpis
    return StateComparisonRow(
        state_label=label,  # type: ignore[arg-type]
        dispatch_mode=sim.dispatch_mode.value,
        total_demand_kwh=k.total_demand_kwh,
        peak_demand_kw=k.peak_demand_kw,
        generator_energy_kwh=k.generator_energy_kwh,
        generator_fuel_l=k.generator_fuel_total_l,
        pv_used_kwh=k.pv_used_kwh,
        battery_soc_min_fraction=k.battery_soc_min_reached,
        battery_soc_end_fraction=k.battery_soc_end_fraction,
        flexible_curtailment_kwh=k.flexible_curtailment_kwh,
        essential_unserved_kwh=k.essential_unserved_kwh,
        critical_unserved_kwh=k.critical_unserved_kwh,
        total_unserved_kwh=k.total_unserved_kwh,
        critical_coverage_fraction=k.critical_service_fraction,
        operating_cost_eur=m.operating_cost_eur,
        total_objective_cost_eur=m.total_objective_cost_eur,
        max_abs_balance_residual_kw=k.max_abs_balance_residual_kw,
    )


def run_scenario_analysis(
    baseline: FestivalConfig,
    spec: ScenarioSpec,
    costs: OptimisationCosts | None = None,
    baseline_sim: SimulationResult | None = None,
    run_lp_recovery: bool = True,
) -> ScenarioRunResult:
    """Execute Baseline vs Disrupted vs LP-Recovered analysis with immutability proof."""
    cost_spec = costs or OptimisationCosts()
    baseline_hash_before = baseline.provenance.input_hash or compute_deterministic_hash(baseline)

    # 1. Baseline simulation (reuse cached baseline_sim when supplied)
    resolved_baseline_sim = (
        baseline_sim
        if baseline_sim is not None
        else run_simulation(baseline, dispatch_mode=DispatchMode.RULE_BASED)
    )

    # 2. Clone & apply scenario disruption
    scenario_cfg = apply_scenario(baseline, spec)
    scenario_hash = scenario_cfg.provenance.input_hash or compute_deterministic_hash(scenario_cfg)

    # 3. Disrupted simulation (myopic rule-based response)
    disrupted_sim = run_simulation(scenario_cfg, dispatch_mode=DispatchMode.RULE_BASED)

    # 4. Recovered simulation (SciPy HiGHS LP optimisation with foresight & critical protection)
    if run_lp_recovery:
        opt_res = optimise_dispatch(
            scenario_cfg,
            costs=cost_spec,
            strict_critical_protection=False,
            terminal_soc_target_fraction=spec.terminal_soc_target_fraction,
            include_baseline_comparison=False,
        )
        recovered_sim = (
            opt_res.simulation_result if opt_res.simulation_result is not None else disrupted_sim
        )
        recovered_status = opt_res.status
        recovered_verified = opt_res.constraints_verified
        lp_explanations = opt_res.explanations
    else:
        recovered_sim = disrupted_sim
        recovered_status = "OPTIMAL"
        recovered_verified = True
        lp_explanations = ()

    # 5. Vulnerability, recovery requirements, and priority-based restoration timeline
    vulnerable_zones = assess_vulnerable_zones(scenario_cfg, disrupted_sim)
    recovery_reqs = compute_recovery_requirements(scenario_cfg, disrupted_sim)
    recovery_timeline = build_recovery_timeline(scenario_cfg, disrupted_sim, spec)

    # 6. Verify baseline config was NEVER mutated
    baseline_hash_after = compute_deterministic_hash(
        baseline.model_copy(
            update={"provenance": baseline.provenance.model_copy(update={"input_hash": None})}
        )
    )
    isolated = baseline_hash_before == baseline_hash_after

    comparison = (
        _to_comparison_row(
            "BASELINE",
            resolved_baseline_sim,
            cost_spec,
            spec.terminal_soc_target_fraction,
            baseline.battery.usable_capacity_kwh,
        ),
        _to_comparison_row(
            "DISRUPTED",
            disrupted_sim,
            cost_spec,
            spec.terminal_soc_target_fraction,
            scenario_cfg.battery.usable_capacity_kwh,
        ),
        _to_comparison_row(
            "RECOVERED",
            recovered_sim,
            cost_spec,
            spec.terminal_soc_target_fraction,
            scenario_cfg.battery.usable_capacity_kwh,
        ),
    )

    provenance = ProvenanceMeta(
        classification=DataProvenance.SIMULATED_RESULT,
        is_synthetic=baseline.provenance.is_synthetic,
        source_note=(
            f"Scenario '{spec.scenario_id}' stress-test & priority recovery comparison "
            f"(baseline hash verified isolated: {isolated})."
        ),
        input_hash=scenario_hash,
    )

    return ScenarioRunResult(
        scenario=spec,
        baseline_config_hash_before=baseline_hash_before,
        baseline_config_hash_after=baseline_hash_after,
        scenario_config_hash=scenario_hash,
        baseline_isolated=isolated,
        baseline_simulation=resolved_baseline_sim,
        disrupted_simulation=disrupted_sim,
        recovered_simulation=recovered_sim,
        recovered_status=recovered_status,
        recovered_constraints_verified=recovered_verified,
        lp_explanations=lp_explanations,
        vulnerable_zones=vulnerable_zones,
        recovery_requirements=recovery_reqs,
        recovery_timeline=recovery_timeline,
        state_comparison=comparison,
        provenance=provenance,
    )
