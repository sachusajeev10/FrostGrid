"""Single-bus energy balance, rule-based dispatch, and priority load allocation."""

from collections.abc import Sequence

from frostgrid.core.constants import POWER_BALANCE_TOL_KW
from frostgrid.core.enums import LoadCriticality, ZoneId
from frostgrid.core.errors import PowerBalanceError
from frostgrid.models.battery import BatteryModel
from frostgrid.models.generator import dispatch_generator_step
from frostgrid.schemas.festival import DistributionBus, ElectricalLoad, GeneratorAsset
from frostgrid.schemas.simulation import BusStepState, LoadStepAllocation

# Reverse priority order for shedding: discretionary -> flexible -> essential -> critical
_SHED_TIERS: tuple[LoadCriticality, ...] = (
    LoadCriticality.DISCRETIONARY,
    LoadCriticality.FLEXIBLE,
    LoadCriticality.ESSENTIAL,
    LoadCriticality.CRITICAL,
)


def format_hour_label(step: int, dt_hours: float) -> str:
    """Format interval index as local clock string (e.g. step 0 -> '00:00')."""
    total_minutes = round(step * dt_hours * 60)
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}"


def allocate_loads_by_priority(
    loads: Sequence[ElectricalLoad],
    demands_kw: Sequence[float],
    available_for_loads_kw: float,
) -> tuple[list[LoadStepAllocation], float, float, float]:
    """Allocate available power to loads protecting higher-criticality tiers first.

    Returns:
        (allocations, flexible_curtailment_kw, essential_unserved_kw, critical_unserved_kw)
    """
    total_demand = sum(demands_kw)
    shortfall = max(0.0, total_demand - max(0.0, available_for_loads_kw))
    reductions = [0.0] * len(loads)

    if shortfall > 1e-12:
        remaining = shortfall
        for tier in _SHED_TIERS:
            if remaining <= 1e-12:
                break
            # Within the same tier, shed explicitly sheddable=True loads before sheddable=False.
            for sheddable_flag in (True, False):
                if remaining <= 1e-12:
                    break
                indices = [
                    i
                    for i, ld in enumerate(loads)
                    if ld.criticality == tier
                    and ld.sheddable == sheddable_flag
                    and demands_kw[i] > 0.0
                ]
                group_total = sum(demands_kw[i] for i in indices)
                if group_total <= 1e-12:
                    continue
                group_shed = min(remaining, group_total)
                for i in indices:
                    reductions[i] = group_shed * (demands_kw[i] / group_total)
                remaining -= group_shed

    allocations: list[LoadStepAllocation] = []
    flex_curtailment = 0.0
    essential_unserved = 0.0
    critical_unserved = 0.0

    for idx, load in enumerate(loads):
        dem = max(0.0, float(demands_kw[idx]))
        red = min(dem, max(0.0, reductions[idx]))
        served = max(0.0, dem - red)

        if load.criticality in (LoadCriticality.DISCRETIONARY, LoadCriticality.FLEXIBLE):
            curtailed = red
            unserved = 0.0
            flex_curtailment += curtailed
        elif load.criticality == LoadCriticality.ESSENTIAL:
            curtailed = 0.0
            unserved = red
            essential_unserved += unserved
        else:
            curtailed = 0.0
            unserved = red
            critical_unserved += unserved

        allocations.append(
            LoadStepAllocation(
                load_id=load.load_id,
                zone_id=load.zone_id,
                criticality=load.criticality,
                demand_kw=dem,
                served_kw=served,
                flexible_curtailed_kw=curtailed,
                unserved_kw=unserved,
            )
        )

    return allocations, flex_curtailment, essential_unserved, critical_unserved


def solve_rule_based_step(
    step: int,
    dt_hours: float,
    ambient_temp_c: float,
    effective_irradiance_wm2: float,
    occupancy_fraction: float,
    loads: Sequence[ElectricalLoad],
    load_demands_kw: Sequence[float],
    heating_demand_kw: float,
    scheduled_demand_kw: float,
    pv_available_kw: float,
    generator: GeneratorAsset,
    gen_availability_fraction: float,
    battery: BatteryModel,
    bus: DistributionBus,
) -> BusStepState:
    """Execute one 15-minute rule-based dispatch step with exact power-balance verification.

    Dispatch priority:
        1. Solar PV serves load first (zero fuel cost).
        2. Solar surplus charges battery; remaining surplus is curtailed.
        3. Net demand deficit is covered by generator (respecting capacity and
           preferring battery-only operation if net load is below generator min stable load
           and the battery can cover it cleanly).
        4. Any remaining deficit discharges the battery up to power/SOC limits.
        5. Remaining shortfall sheds DISCRETIONARY/FLEXIBLE into flexible_curtailment_kw,
           then reports ESSENTIAL/CRITICAL deficits separately as unserved_kw.
    """
    total_demand_kw = sum(load_demands_kw)
    pv_avail = max(0.0, float(pv_available_kw))
    pv_used = min(pv_avail, total_demand_kw)
    pv_surplus = max(0.0, pv_avail - pv_used)
    net_load_kw = max(0.0, total_demand_kw - pv_used)

    gen_avail_kw = max(0.0, generator.rated_power_kw * gen_availability_fraction)
    gen_min_stable_kw = (
        min(generator.min_stable_load_kw, gen_avail_kw) if gen_availability_fraction > 0.0 else 0.0
    )

    bat_charge_req = 0.0
    bat_discharge_req = 0.0
    gen_req_kw = 0.0
    enforce_min_stable = True

    # Cap supply and discharge to respect aggregated bus thermal throughput limit.
    bus_cap_kw = bus.max_throughput_kw
    if pv_used > bus_cap_kw:
        pv_used = bus_cap_kw
        pv_surplus = 0.0
        net_load_kw = max(0.0, total_demand_kw - pv_used)
        pv_curtailment = max(0.0, pv_avail - pv_used)

    if pv_surplus > 0.0:
        # Excess solar charges battery; remaining surplus is curtailed.
        bat_charge_req = min(pv_surplus, battery.max_charge_kw(), max(0.0, bus_cap_kw - pv_used))
        pv_used += bat_charge_req
        pv_curtailment = max(0.0, pv_avail - pv_used)
    elif net_load_kw > 0.0:
        pv_curtailment = 0.0
        remaining_bus_supply_kw = max(0.0, bus_cap_kw - pv_used)
        if gen_avail_kw <= 0.0:
            # Generator outage: battery covers as much as physically possible.
            bat_discharge_req = min(
                net_load_kw, battery.max_discharge_kw(), remaining_bus_supply_kw
            )
        elif net_load_kw < gen_min_stable_kw and battery.max_discharge_kw() >= net_load_kw:
            # Avoid running generator lightly below min stable load when BESS can cover cleanly.
            bat_discharge_req = min(net_load_kw, remaining_bus_supply_kw)
        elif net_load_kw < gen_min_stable_kw:
            # Generator must run; absorb excess above net_load into battery if room exists.
            room_kw = min(battery.max_charge_kw(), max(0.0, bus_cap_kw - total_demand_kw))
            excess_kw = gen_min_stable_kw - net_load_kw
            if room_kw >= excess_kw:
                gen_req_kw = min(gen_min_stable_kw, remaining_bus_supply_kw)
                bat_charge_req = max(0.0, gen_req_kw - net_load_kw)
            else:
                gen_req_kw = min(net_load_kw + room_kw, remaining_bus_supply_kw)
                bat_charge_req = max(0.0, gen_req_kw - net_load_kw)
                enforce_min_stable = False
        else:
            gen_req_kw = min(net_load_kw, gen_avail_kw, remaining_bus_supply_kw)
            deficit_after_gen = max(0.0, net_load_kw - gen_req_kw)
            if deficit_after_gen > 0.0:
                bat_discharge_req = min(
                    deficit_after_gen,
                    battery.max_discharge_kw(),
                    max(0.0, remaining_bus_supply_kw - gen_req_kw),
                )
    else:
        pv_curtailment = 0.0

    gen_result = dispatch_generator_step(
        generator=generator,
        requested_kw=gen_req_kw,
        availability_fraction=gen_availability_fraction,
        dt_hours=dt_hours,
        enforce_min_stable=enforce_min_stable,
    )
    generator_below_min_stable = (
        gen_result.online and gen_result.output_kw < gen_min_stable_kw - 1e-6
    )
    bat_result = battery.step(
        charge_request_kw=bat_charge_req,
        discharge_request_kw=bat_discharge_req,
    )

    available_for_loads = (
        gen_result.output_kw + pv_used + bat_result.discharge_kw - bat_result.charge_kw
    )
    allocations, flex_curt_kw, ess_unserved_kw, crit_unserved_kw = allocate_loads_by_priority(
        loads=loads,
        demands_kw=load_demands_kw,
        available_for_loads_kw=available_for_loads,
    )
    total_unserved_kw = ess_unserved_kw + crit_unserved_kw
    served_load_kw = sum(a.served_kw for a in allocations)

    # Power-balance check: sources + sheds == demand + charging
    supply_side = (
        gen_result.output_kw
        + pv_used
        + bat_result.discharge_kw
        + flex_curt_kw
        + total_unserved_kw
    )
    demand_side = total_demand_kw + bat_result.charge_kw
    residual_kw = supply_side - demand_side

    if abs(residual_kw) > POWER_BALANCE_TOL_KW:
        raise PowerBalanceError(
            f"Power balance violated at step {step} ({format_hour_label(step, dt_hours)}): "
            f"residual={residual_kw:.8f} kW exceeds tolerance {POWER_BALANCE_TOL_KW} kW.",
            details={
                "step": step,
                "supply_side_kw": supply_side,
                "demand_side_kw": demand_side,
                "residual_kw": residual_kw,
            },
        )

    # Bus throughput check (active power flowing through the aggregated bus)
    bus_throughput_kw = max(
        gen_result.output_kw + pv_used + bat_result.discharge_kw,
        served_load_kw + bat_result.charge_kw,
    )
    bus_overload_kw = max(0.0, bus_throughput_kw - bus.max_throughput_kw)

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
        hour_label=format_hour_label(step, dt_hours),
        ambient_temp_c=float(ambient_temp_c),
        effective_irradiance_wm2=float(effective_irradiance_wm2),
        occupancy_fraction=float(occupancy_fraction),
        total_demand_kw=total_demand_kw,
        heating_demand_kw=float(heating_demand_kw),
        scheduled_demand_kw=float(scheduled_demand_kw),
        served_load_kw=served_load_kw,
        flexible_curtailment_kw=flex_curt_kw,
        essential_unserved_kw=ess_unserved_kw,
        critical_unserved_kw=crit_unserved_kw,
        total_unserved_kw=total_unserved_kw,
        pv_available_kw=pv_avail,
        pv_used_kw=pv_used,
        pv_curtailment_kw=pv_curtailment,
        generator_available_kw=gen_result.available_kw,
        generator_output_kw=gen_result.output_kw,
        generator_online=gen_result.online,
        generator_below_min_stable=generator_below_min_stable,
        generator_fuel_l=gen_result.fuel_l,
        battery_charge_kw=bat_result.charge_kw,
        battery_discharge_kw=bat_result.discharge_kw,
        battery_loss_kw=bat_result.loss_kw,
        battery_soc_start_fraction=bat_result.soc_start_fraction,
        battery_soc_end_fraction=bat_result.soc_end_fraction,
        battery_energy_end_kwh=bat_result.energy_end_kwh,
        bus_throughput_kw=bus_throughput_kw,
        bus_overload_kw=bus_overload_kw,
        balance_residual_kw=residual_kw,
        zone_demand_kw=zone_demand,
        zone_served_kw=zone_served,
        zone_curtailed_kw=zone_curtailed,
        zone_unserved_kw=zone_unserved,
        load_allocations=tuple(allocations),
    )
