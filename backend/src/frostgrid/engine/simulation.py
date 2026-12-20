"""Deterministic 96-step microgrid simulation orchestrator."""

from __future__ import annotations

from typing import TYPE_CHECKING

from frostgrid.core.constants import POWER_BALANCE_TOL_KW
from frostgrid.core.enums import DataProvenance, DispatchMode, LoadCriticality, ZoneId
from frostgrid.core.errors import PowerBalanceError
from frostgrid.core.hashing import compute_deterministic_hash
from frostgrid.engine.microgrid import format_hour_label, solve_rule_based_step
from frostgrid.models.battery import BatteryModel
from frostgrid.models.demand import evaluate_scheduled_demand
from frostgrid.models.generator import evaluate_generator_limits
from frostgrid.models.heating import evaluate_heating_demand
from frostgrid.models.solar import evaluate_solar_generation
from frostgrid.models.weather import evaluate_weather
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.simulation import (
    BusStepState,
    LoadSimulationSummary,
    LoadStepAllocation,
    SimulationKPIs,
    SimulationResult,
    ZoneSimulationSummary,
)

if TYPE_CHECKING:
    from frostgrid.schemas.optimisation import DispatchPlan


def _compute_summaries_and_kpis(
    config: FestivalConfig,
    step_states: tuple[BusStepState, ...],
) -> tuple[tuple[ZoneSimulationSummary, ...], tuple[LoadSimulationSummary, ...], SimulationKPIs]:
    dt = config.dt_hours

    # Zone-level aggregation
    zone_summaries: list[ZoneSimulationSummary] = []
    for zone in config.zones:
        zk = zone.zone_id.value
        zone_summaries.append(
            ZoneSimulationSummary(
                zone_id=ZoneId(zk),
                demand_kwh=sum(s.zone_demand_kw[zk] for s in step_states) * dt,
                served_kwh=sum(s.zone_served_kw[zk] for s in step_states) * dt,
                flexible_curtailed_kwh=sum(s.zone_curtailed_kw[zk] for s in step_states) * dt,
                unserved_kwh=sum(s.zone_unserved_kw[zk] for s in step_states) * dt,
                peak_demand_kw=max(s.zone_demand_kw[zk] for s in step_states),
            )
        )

    # Load-level aggregation
    load_summaries: list[LoadSimulationSummary] = []
    critical_demand_kwh = 0.0
    for idx, load in enumerate(config.loads):
        dems = [s.load_allocations[idx].demand_kw for s in step_states]
        srvs = [s.load_allocations[idx].served_kw for s in step_states]
        crts = [s.load_allocations[idx].flexible_curtailed_kw for s in step_states]
        unsv = [s.load_allocations[idx].unserved_kw for s in step_states]
        d_kwh = sum(dems) * dt
        if load.criticality == LoadCriticality.CRITICAL:
            critical_demand_kwh += d_kwh
        load_summaries.append(
            LoadSimulationSummary(
                load_id=load.load_id,
                zone_id=load.zone_id,
                criticality=load.criticality,
                demand_kwh=d_kwh,
                served_kwh=sum(srvs) * dt,
                flexible_curtailed_kwh=sum(crts) * dt,
                unserved_kwh=sum(unsv) * dt,
                peak_demand_kw=max(dems),
            )
        )

    total_demand_kwh = sum(s.total_demand_kw for s in step_states) * dt
    total_served_kwh = sum(s.served_load_kw for s in step_states) * dt
    critical_unserved_kwh = sum(s.critical_unserved_kw for s in step_states) * dt
    essential_unserved_kwh = sum(s.essential_unserved_kw for s in step_states) * dt
    flex_curtailment_kwh = sum(s.flexible_curtailment_kw for s in step_states) * dt
    total_unserved_kwh = critical_unserved_kwh + essential_unserved_kwh

    peak_step_state = max(step_states, key=lambda s: s.total_demand_kw)
    crit_service_frac = (
        1.0
        if critical_demand_kwh <= 1e-12
        else max(0.0, min(1.0, 1.0 - critical_unserved_kwh / critical_demand_kwh))
    )
    overall_service_frac = (
        1.0
        if total_demand_kwh <= 1e-12
        else max(0.0, min(1.0, total_served_kwh / total_demand_kwh))
    )

    kpis = SimulationKPIs(
        total_demand_kwh=total_demand_kwh,
        total_served_kwh=total_served_kwh,
        heating_demand_kwh=sum(s.heating_demand_kw for s in step_states) * dt,
        scheduled_demand_kwh=sum(s.scheduled_demand_kw for s in step_states) * dt,
        peak_demand_kw=peak_step_state.total_demand_kw,
        peak_demand_step=peak_step_state.step,
        flexible_curtailment_kwh=flex_curtailment_kwh,
        essential_unserved_kwh=essential_unserved_kwh,
        critical_unserved_kwh=critical_unserved_kwh,
        total_unserved_kwh=total_unserved_kwh,
        critical_service_fraction=crit_service_frac,
        overall_service_fraction=overall_service_frac,
        pv_available_kwh=sum(s.pv_available_kw for s in step_states) * dt,
        pv_used_kwh=sum(s.pv_used_kw for s in step_states) * dt,
        pv_curtailment_kwh=sum(s.pv_curtailment_kw for s in step_states) * dt,
        generator_energy_kwh=sum(s.generator_output_kw for s in step_states) * dt,
        generator_fuel_total_l=sum(s.generator_fuel_l for s in step_states),
        generator_online_steps=sum(1 for s in step_states if s.generator_online),
        generator_peak_utilization_fraction=max(
            s.generator_output_kw / config.generator.rated_power_kw for s in step_states
        ),
        battery_charged_kwh=sum(s.battery_charge_kw for s in step_states) * dt,
        battery_discharged_kwh=sum(s.battery_discharge_kw for s in step_states) * dt,
        battery_loss_kwh=sum(s.battery_loss_kw for s in step_states) * dt,
        battery_soc_min_reached=min(s.battery_soc_end_fraction for s in step_states),
        battery_soc_max_reached=max(s.battery_soc_end_fraction for s in step_states),
        battery_soc_end_fraction=step_states[-1].battery_soc_end_fraction,
        max_abs_balance_residual_kw=max(abs(s.balance_residual_kw) for s in step_states),
        bus_overload_steps=sum(1 for s in step_states if s.bus_overload_kw > 1e-6),
        shortage_steps=sum(1 for s in step_states if s.total_unserved_kw > 1e-6),
        curtailment_steps=sum(1 for s in step_states if s.flexible_curtailment_kw > 1e-6),
    )
    return tuple(zone_summaries), tuple(load_summaries), kpis


def _build_planned_step_state(
    step: int,
    config: FestivalConfig,
    ambient_temp_c: float,
    effective_irradiance_wm2: float,
    occupancy_fraction: float,
    load_demands_kw: list[float],
    heating_demand_kw: float,
    scheduled_demand_kw: float,
    pv_available_kw: float,
    gen_available_kw: float,
    soc_start: float,
    plan: DispatchPlan,
) -> BusStepState:
    """Build a verified BusStepState from a pre-solved LP DispatchPlan."""
    dt = config.dt_hours
    bat = config.battery
    gen_out = plan.generator_output_kw[step]
    pv_used = plan.pv_used_kw[step]
    pv_curt = max(0.0, pv_available_kw - pv_used)
    bat_ch = plan.battery_charge_kw[step]
    bat_dis = plan.battery_discharge_kw[step]
    e_end = plan.battery_energy_end_kwh[step]
    soc_end = max(0.0, min(1.0, e_end / bat.usable_capacity_kwh))

    bat_loss = (1.0 - bat.charge_efficiency) * bat_ch + (
        (1.0 / bat.discharge_efficiency) - 1.0
    ) * bat_dis
    gen_online = gen_out > 1e-6
    gen_fuel = (
        (config.generator.no_load_fuel_l_per_hr + config.generator.fuel_rate_l_per_kwh * gen_out) * dt
        if gen_online
        else 0.0
    )

    allocations: list[LoadStepAllocation] = []
    flex_curt_total = 0.0
    ess_unsv_total = 0.0
    crit_unsv_total = 0.0
    for idx, load in enumerate(config.loads):
        dem = max(0.0, load_demands_kw[idx])
        curt = max(0.0, plan.flex_curtailment_kw_by_step[step][idx])
        unsv = max(0.0, plan.unserved_kw_by_step[step][idx])
        served = max(0.0, dem - curt - unsv)
        flex_curt_total += curt
        if load.criticality == LoadCriticality.ESSENTIAL:
            ess_unsv_total += unsv
        elif load.criticality == LoadCriticality.CRITICAL:
            crit_unsv_total += unsv
        allocations.append(
            LoadStepAllocation(
                load_id=load.load_id,
                zone_id=load.zone_id,
                criticality=load.criticality,
                demand_kw=dem,
                served_kw=served,
                flexible_curtailed_kw=curt,
                unserved_kw=unsv,
            )
        )

    total_demand_kw = sum(load_demands_kw)
    total_unserved_kw = ess_unsv_total + crit_unsv_total
    served_load_kw = sum(a.served_kw for a in allocations)

    supply_side = gen_out + pv_used + bat_dis + flex_curt_total + total_unserved_kw
    demand_side = total_demand_kw + bat_ch
    residual_kw = supply_side - demand_side
    if abs(residual_kw) > POWER_BALANCE_TOL_KW:
        raise PowerBalanceError(
            f"LP dispatch violated power balance at step {step}: residual={residual_kw:.8f} kW.",
            details={"step": step, "residual_kw": residual_kw},
        )

    bus_throughput_kw = max(gen_out + pv_used + bat_dis, served_load_kw + bat_ch)
    bus_overload_kw = max(0.0, bus_throughput_kw - config.bus.max_throughput_kw)

    zone_demand = {z.value: 0.0 for z in ZoneId}
    zone_served = {z.value: 0.0 for z in ZoneId}
    zone_curtailed = {z.value: 0.0 for z in ZoneId}
    zone_unserved = {z.value: 0.0 for z in ZoneId}
    for alloc in allocations:
        zk = alloc.zone_id.value
        zone_demand[zk] += alloc.demand_kw
        zone_served[zk] += alloc.served_kw
        zone_curtailed[zk] += alloc.flexible_curtailed_kw
        zone_unserved[zk] += alloc.unserved_kw

    return BusStepState(
        step=step,
        hour_label=format_hour_label(step, dt),
        ambient_temp_c=float(ambient_temp_c),
        effective_irradiance_wm2=float(effective_irradiance_wm2),
        occupancy_fraction=float(occupancy_fraction),
        total_demand_kw=total_demand_kw,
        heating_demand_kw=float(heating_demand_kw),
        scheduled_demand_kw=float(scheduled_demand_kw),
        served_load_kw=served_load_kw,
        flexible_curtailment_kw=flex_curt_total,
        essential_unserved_kw=ess_unsv_total,
        critical_unserved_kw=crit_unsv_total,
        total_unserved_kw=total_unserved_kw,
        pv_available_kw=pv_available_kw,
        pv_used_kw=pv_used,
        pv_curtailment_kw=pv_curt,
        generator_available_kw=gen_available_kw,
        generator_output_kw=gen_out,
        generator_online=gen_online,
        generator_fuel_l=gen_fuel,
        battery_charge_kw=bat_ch,
        battery_discharge_kw=bat_dis,
        battery_loss_kw=bat_loss,
        battery_soc_start_fraction=soc_start,
        battery_soc_end_fraction=soc_end,
        battery_energy_end_kwh=e_end,
        bus_throughput_kw=bus_throughput_kw,
        bus_overload_kw=bus_overload_kw,
        balance_residual_kw=residual_kw,
        zone_demand_kw=zone_demand,
        zone_served_kw=zone_served,
        zone_curtailed_kw=zone_curtailed,
        zone_unserved_kw=zone_unserved,
        load_allocations=tuple(allocations),
    )


def run_simulation(
    config: FestivalConfig,
    dispatch_mode: DispatchMode = DispatchMode.RULE_BASED,
    dispatch_plan: DispatchPlan | None = None,
) -> SimulationResult:
    """Run a deterministic 24-hour (96-step) simulation without mutating input config.

    Supports RULE_BASED priority dispatch and OPTIMISED_LP (given a solved DispatchPlan).
    """
    if dispatch_mode == DispatchMode.OPTIMISED_LP and dispatch_plan is None:
        raise ValueError(
            "DispatchMode.OPTIMISED_LP requires a solved dispatch_plan from optimise_dispatch()."
        )

    # 1. Weather model
    weather_out = evaluate_weather(config.weather)
    # 2. Heating demand model
    heating_out = evaluate_heating_demand(
        config.loads, weather_out, config.occupancy.occupancy_fraction
    )
    # 3. Scheduled + heating electrical demand model
    demand_out = evaluate_scheduled_demand(
        config.loads, weather_out, config.occupancy.occupancy_fraction, heating_out
    )
    # 4. Solar PV generation model
    solar_out = evaluate_solar_generation(config.solar_pv, weather_out)
    # 5. Generator limits envelope
    gen_limits = evaluate_generator_limits(config.generator)

    # 6 & 7. Step through all 96 intervals enforcing single-bus power balance
    step_states: list[BusStepState] = []
    if dispatch_mode == DispatchMode.RULE_BASED:
        battery = BatteryModel(config.battery, dt_hours=config.dt_hours)
        for step in range(config.steps):
            state = solve_rule_based_step(
                step=step,
                dt_hours=config.dt_hours,
                ambient_temp_c=float(weather_out.ambient_temp_c[step]),
                effective_irradiance_wm2=float(weather_out.effective_irradiance_wm2[step]),
                occupancy_fraction=float(config.occupancy.occupancy_fraction[step]),
                loads=config.loads,
                load_demands_kw=demand_out.total_per_load_kw[:, step].tolist(),
                heating_demand_kw=float(demand_out.total_heating_kw[step]),
                scheduled_demand_kw=float(demand_out.total_scheduled_kw[step]),
                pv_available_kw=float(solar_out.available_ac_kw[step]),
                generator=config.generator,
                gen_availability_fraction=float(gen_limits.availability_mask[step]),
                battery=battery,
                bus=config.bus,
            )
            step_states.append(state)
    else:
        assert dispatch_plan is not None
        prev_soc = config.battery.soc_init_fraction
        for step in range(config.steps):
            state = _build_planned_step_state(
                step=step,
                config=config,
                ambient_temp_c=float(weather_out.ambient_temp_c[step]),
                effective_irradiance_wm2=float(weather_out.effective_irradiance_wm2[step]),
                occupancy_fraction=float(config.occupancy.occupancy_fraction[step]),
                load_demands_kw=demand_out.total_per_load_kw[:, step].tolist(),
                heating_demand_kw=float(demand_out.total_heating_kw[step]),
                scheduled_demand_kw=float(demand_out.total_scheduled_kw[step]),
                pv_available_kw=float(solar_out.available_ac_kw[step]),
                gen_available_kw=float(gen_limits.max_available_kw[step]),
                soc_start=prev_soc,
                plan=dispatch_plan,
            )
            prev_soc = state.battery_soc_end_fraction
            step_states.append(state)

    states_tuple = tuple(step_states)
    zone_summaries, load_summaries, kpis = _compute_summaries_and_kpis(config, states_tuple)

    input_hash = config.provenance.input_hash or compute_deterministic_hash(config)
    provenance = ProvenanceMeta(
        classification=DataProvenance.SIMULATED_RESULT,
        is_synthetic=config.provenance.is_synthetic,
        source_note=(
            f"Deterministic 96-step {dispatch_mode.value} simulation derived from "
            f"config '{config.festival_id}' (physics-based models, no ML)."
        ),
        input_hash=input_hash,
    )

    return SimulationResult(
        festival_id=config.festival_id,
        dispatch_mode=dispatch_mode,
        dt_hours=config.dt_hours,
        steps=states_tuple,
        zone_summaries=zone_summaries,
        load_summaries=load_summaries,
        kpis=kpis,
        provenance=provenance,
    )
