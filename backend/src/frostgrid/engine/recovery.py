"""Vulnerable zone assessment, recovery requirements, and priority-based load restoration."""

from __future__ import annotations

from frostgrid.core.enums import LoadCriticality
from frostgrid.engine.microgrid import format_hour_label
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.scenario import (
    RecoveryRequirements,
    RecoveryTimeline,
    RestorationEvent,
    ScenarioSpec,
    VulnerableZoneAssessment,
)
from frostgrid.schemas.simulation import SimulationResult


def assess_vulnerable_zones(
    config: FestivalConfig,
    disrupted_sim: SimulationResult,
) -> tuple[VulnerableZoneAssessment, ...]:
    """Identify and rank all five festival zones by disruption impact."""
    assessments: list[VulnerableZoneAssessment] = []

    for zone in config.zones:
        zk = zone.zone_id.value
        z_summary = next(z for z in disrupted_sim.zone_summaries if z.zone_id == zone.zone_id)
        z_loads = [ls for ls in disrupted_sim.load_summaries if ls.zone_id == zone.zone_id]

        crit_unserved_kwh = sum(
            ls.unserved_kwh for ls in z_loads if ls.criticality == LoadCriticality.CRITICAL
        )
        affected_ids = tuple(
            ls.load_id
            for ls in z_loads
            if ls.unserved_kwh > 1e-4 or ls.flexible_curtailed_kwh > 1e-4
        )
        peak_shortfall_kw = max(
            s.zone_unserved_kw[zk] + s.zone_curtailed_kw[zk] for s in disrupted_sim.steps
        )

        if crit_unserved_kwh > 1e-4:
            severity = "CRITICAL"
            reason = (
                f"Critical load lost {crit_unserved_kwh:.1f} kWh; immediate backup or "
                "battery reserve intervention required."
            )
        elif z_summary.unserved_kwh > 1e-4:
            severity = "HIGH"
            reason = (
                f"Essential demand lost {z_summary.unserved_kwh:.1f} kWh during disruption "
                f"(peak shortfall {peak_shortfall_kw:.1f} kW)."
            )
        elif z_summary.flexible_curtailed_kwh > 1e-4:
            severity = "MODERATE"
            reason = (
                f"Flexible/discretionary loads shed {z_summary.flexible_curtailed_kwh:.1f} kWh "
                "to protect higher-priority zones."
            )
        else:
            severity = "NOMINAL"
            reason = "Zone remained fully supplied throughout the scenario."

        assessments.append(
            VulnerableZoneAssessment(
                zone_id=zone.zone_id,
                zone_code=zone.code,
                zone_name=zone.name,
                severity=severity,
                demand_kwh=z_summary.demand_kwh,
                unserved_kwh=z_summary.unserved_kwh,
                critical_unserved_kwh=crit_unserved_kwh,
                flexible_curtailed_kwh=z_summary.flexible_curtailed_kwh,
                peak_shortfall_kw=peak_shortfall_kw,
                affected_load_ids=affected_ids,
                vulnerability_reason=reason,
            )
        )

    assessments.sort(
        key=lambda a: (
            -a.critical_unserved_kwh,
            -a.unserved_kwh,
            -a.flexible_curtailed_kwh,
            a.zone_code,
        )
    )
    return tuple(assessments)


def compute_recovery_requirements(
    config: FestivalConfig,
    disrupted_sim: SimulationResult,
) -> RecoveryRequirements:
    """Quantify backup generation, storage energy, and practical mitigation steps."""
    kpis = disrupted_sim.kpis
    peak_unserved_kw = max(s.total_unserved_kw for s in disrupted_sim.steps)
    peak_total_deficit_kw = max(
        s.total_unserved_kw + s.flexible_curtailment_kw for s in disrupted_sim.steps
    )
    # Adjust required battery reserve upward by discharge efficiency
    eta_dis = config.battery.discharge_efficiency
    extra_storage_kwh = kpis.total_unserved_kwh / eta_dis if kpis.total_unserved_kwh > 1e-4 else 0.0
    recovery_minutes = kpis.shortage_steps * 15

    actions: list[str] = []
    if kpis.critical_unserved_kwh > 1e-4:
        actions.append(
            f"Deploy at least {peak_unserved_kw:.0f} kW mobile backup generation or pre-charge BESS "
            f"to eliminate {kpis.critical_unserved_kwh:.1f} kWh of critical load loss."
        )
    if kpis.essential_unserved_kwh > 1e-4:
        actions.append(
            f"Add ~{extra_storage_kwh:.0f} kWh usable battery reserve (efficiency-adjusted) or "
            "stage electric tent heating at 50% setback during peak stress."
        )
    if kpis.flexible_curtailment_kwh > 1e-4:
        actions.append(
            "Pre-schedule discretionary decorative lighting and stage effects off-peak when "
            "generator headroom falls below 15%."
        )
    if kpis.generator_peak_utilization_fraction >= 0.90:
        actions.append(
            f"Generator peaked at {kpis.generator_peak_utilization_fraction * 100:.1f}% capacity; "
            "maintain a spinning reserve buffer before restoring non-critical zones."
        )
    if not actions:
        actions.append(
            "Current assets absorbed the scenario with zero unserved or curtailed load. "
            "Maintain pre-event battery SOC ≥ 65% as contingency margin."
        )

    return RecoveryRequirements(
        additional_backup_power_kw=peak_total_deficit_kw,
        additional_storage_energy_kwh=extra_storage_kwh,
        critical_deficit_kwh=kpis.critical_unserved_kwh,
        essential_deficit_kwh=kpis.essential_unserved_kwh,
        estimated_recovery_duration_minutes=recovery_minutes,
        recommended_actions=tuple(actions),
    )


def build_recovery_timeline(
    scenario_config: FestivalConfig,
    disrupted_sim: SimulationResult,
    spec: ScenarioSpec,
) -> RecoveryTimeline:
    """Build a ramp-safe, priority-ordered load restoration sequence after disruption.

    Loads impacted during the crisis are ordered strictly by (priority_rank, load_id):
        1. CRITICAL (safety, CCTV, cold chain)
        2. ESSENTIAL (tent heating, hot food)
        3. FLEXIBLE (ventilation, POS, PA audio, backstage heat)
        4. DISCRETIONARY (decorative LEDs, stage wash lighting)

    At each post-disruption interval, a load is restored only if available supply
    (generator + solar PV + available battery discharge) minus already-active loads
    and the safety reserve_buffer_kw covers its required restoration power.
    """
    dt = scenario_config.dt_hours
    impacted_steps = [
        s.step
        for s in disrupted_sim.steps
        if s.total_unserved_kw > 1e-4 or s.flexible_curtailment_kw > 1e-4
    ]

    if not impacted_steps:
        return RecoveryTimeline(
            recovery_start_step=0,
            recovery_start_label=format_hour_label(0, dt),
            full_restoration_step=0,
            full_restoration_label=format_hour_label(0, dt),
            reserve_buffer_kw=spec.reserve_buffer_kw,
            events=(),
            restored_critical_count=0,
            total_curtailed_or_shed_loads=0,
            summary_note="No load shedding or unserved demand occurred; no restoration sequence required.",
        )

    # Identify every load that was curtailed or unserved during the scenario
    impacted_load_ids = {
        ls.load_id
        for ls in disrupted_sim.load_summaries
        if ls.unserved_kwh > 1e-4 or ls.flexible_curtailed_kwh > 1e-4
    }
    ordered_loads = sorted(
        (ld for ld in scenario_config.loads if ld.load_id in impacted_load_ids),
        key=lambda ld: (ld.priority_rank, ld.load_id),
    )

    # Recovery begins at the first step after the final shortage/curtailment interval,
    # or the first step where generator rebounds if the outage persists to the horizon end.
    last_impact_step = max(impacted_steps)
    first_impact_step = min(impacted_steps)
    recovery_start_step = min(last_impact_step + 1, scenario_config.steps - 1)
    if last_impact_step == scenario_config.steps - 1:
        rebound = [
            s.step
            for s in disrupted_sim.steps
            if s.step > first_impact_step and s.generator_available_kw > 0.0
        ]
        recovery_start_step = rebound[0] if rebound else first_impact_step

    pending_loads = list(ordered_loads)
    events: list[RestorationEvent] = []
    restored_critical_count = 0

    for step in range(recovery_start_step, scenario_config.steps):
        if not pending_loads:
            break
        state = disrupted_sim.steps[step]
        # Available capacity uses start-of-step battery energy (never post-discharge end energy).
        energy_start_kwh = (
            state.battery_soc_start_fraction * scenario_config.battery.usable_capacity_kwh
        )
        bat_headroom_kw = (
            min(
                scenario_config.battery.max_discharge_kw,
                max(
                    0.0,
                    (
                        energy_start_kwh
                        - scenario_config.battery.soc_min_fraction
                        * scenario_config.battery.usable_capacity_kwh
                    )
                    * scenario_config.battery.discharge_efficiency
                    / dt,
                ),
            )
            if state.battery_soc_start_fraction > scenario_config.battery.soc_min_fraction + 0.02
            else 0.0
        )
        total_supply_cap_kw = min(
            scenario_config.bus.max_throughput_kw,
            state.generator_available_kw + state.pv_available_kw + bat_headroom_kw,
        )
        # Track running total of already-committed loads (avoid double-counting candidate load).
        committed_kw = state.served_load_kw

        still_pending = []
        for load in pending_loads:
            alloc = next(a for a in state.load_allocations if a.load_id == load.load_id)
            restore_kw = max(alloc.demand_kw * load.min_restore_fraction, load.base_load_kw)
            if restore_kw <= 1e-4:
                restore_kw = alloc.demand_kw

            # Exclude candidate load's own already-served portion so incremental need is exact.
            committed_other_kw = max(0.0, committed_kw - alloc.served_kw)
            incremental_kw = max(0.0, restore_kw - alloc.served_kw)
            effective_reserve_kw = (
                0.0 if load.criticality == LoadCriticality.CRITICAL else spec.reserve_buffer_kw
            )
            available_margin_kw = max(
                0.0, total_supply_cap_kw - committed_other_kw - effective_reserve_kw
            )

            # Check full capacity including all other committed loads (never cause overload).
            if restore_kw <= available_margin_kw + 1e-6:
                committed_kw = committed_other_kw + restore_kw
                remaining_after_kw = max(0.0, available_margin_kw - restore_kw)
                if load.criticality == LoadCriticality.CRITICAL:
                    restored_critical_count += 1
                events.append(
                    RestorationEvent(
                        step=step,
                        hour_label=format_hour_label(step, dt),
                        load_id=load.load_id,
                        load_name=load.name,
                        zone_id=load.zone_id,
                        priority_rank=load.priority_rank,
                        criticality=load.criticality.value,
                        restored_kw=restore_kw,
                        remaining_headroom_kw=remaining_after_kw,
                        rationale=(
                            f"Priority rank {load.priority_rank} ({load.criticality.value}) "
                            f"restored (+{incremental_kw:.1f} kW net) with "
                            f"{remaining_after_kw:.1f} kW post-step reserve margin."
                        ),
                    )
                )
            else:
                still_pending.append(load)
        pending_loads = still_pending

    full_step = events[-1].step if (events and not pending_loads) else None
    full_label = format_hour_label(full_step, dt) if full_step is not None else None

    if pending_loads:
        summary = (
            f"Restored {len(events)} of {len(ordered_loads)} impacted loads starting "
            f"{format_hour_label(recovery_start_step, dt)}; {len(pending_loads)} lower-priority "
            "loads remain deferred within the 24-hour horizon to protect reserve margin."
        )
    else:
        summary = (
            f"All {len(ordered_loads)} impacted loads sequenced for priority restoration between "
            f"{format_hour_label(recovery_start_step, dt)} and {full_label} "
            f"(reserve buffer: {spec.reserve_buffer_kw:.0f} kW)."
        )

    return RecoveryTimeline(
        recovery_start_step=recovery_start_step,
        recovery_start_label=format_hour_label(recovery_start_step, dt),
        full_restoration_step=full_step,
        full_restoration_label=full_label,
        reserve_buffer_kw=spec.reserve_buffer_kw,
        events=tuple(events),
        restored_critical_count=restored_critical_count,
        total_curtailed_or_shed_loads=len(ordered_loads),
        summary_note=summary,
    )
