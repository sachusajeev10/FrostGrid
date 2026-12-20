"""Energy Resilience Passport scoring and baseline-vs-improved comparison service."""

from __future__ import annotations

from frostgrid.core.enums import DataProvenance, DispatchMode, LoadCriticality
from frostgrid.core.hashing import compute_deterministic_hash
from frostgrid.engine.scenario import get_scenario_presets, run_scenario_analysis
from frostgrid.engine.simulation import run_simulation
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.festival import FestivalConfig
from frostgrid.schemas.passport import (
    ConfigurationAssessment,
    DimensionScore,
    PassportRecommendation,
    ResilienceGrade,
    ResiliencePassport,
    ResilienceUpgradeChange,
)


def _clamp_score(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 2)


def _grade_from_score(score: float) -> ResilienceGrade:
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 55.0:
        return "D"
    return "F"


def _status_from_score(score: float) -> str:
    if score >= 85.0:
        return "STRONG"
    if score >= 70.0:
        return "ADEQUATE"
    if score >= 50.0:
        return "WEAK"
    return "CRITICAL"


def build_improved_config(baseline: FestivalConfig) -> tuple[FestivalConfig, tuple[ResilienceUpgradeChange, ...]]:
    """Create a realistic, deterministic improved festival configuration clone.

    Upgrades address the primary bottlenecks surfaced by crisis testing without
    mutating the baseline configuration.
    """
    cloned = baseline.model_copy(deep=True)
    new_gen_kw = max(cloned.generator.rated_power_kw, 180.0)
    new_bat_kwh = max(cloned.battery.usable_capacity_kwh, 360.0)
    new_bat_kw = max(cloned.battery.max_discharge_kw, 80.0)
    new_init_soc = min(cloned.battery.soc_max_fraction, max(cloned.battery.soc_init_fraction, 0.90))

    improved = cloned.model_copy(
        update={
            "name": f"{baseline.name} — Resilience Upgrade",
            "generator": cloned.generator.model_copy(update={"rated_power_kw": new_gen_kw}),
            "battery": cloned.battery.model_copy(
                update={
                    "usable_capacity_kwh": new_bat_kwh,
                    "max_charge_kw": new_bat_kw,
                    "max_discharge_kw": new_bat_kw,
                    "soc_init_fraction": new_init_soc,
                }
            ),
            "provenance": cloned.provenance.model_copy(
                update={
                    "source_note": (
                        "Deterministic upgraded synthetic configuration derived from baseline "
                        "to demonstrate quantifiable resilience improvements."
                    )
                }
            ),
        }
    ).with_input_hash()

    changes = (
        ResilienceUpgradeChange(
            parameter="Generator Capacity (rated_power_kw)",
            baseline_value=f"{baseline.generator.rated_power_kw:.0f} kW",
            improved_value=f"{new_gen_kw:.0f} kW",
            engineering_rationale="Adds +30 kW peak headroom (e.g., small auxiliary parallel genset) for cold waves.",
        ),
        ResilienceUpgradeChange(
            parameter="Battery Usable Energy (usable_capacity_kwh)",
            baseline_value=f"{baseline.battery.usable_capacity_kwh:.0f} kWh",
            improved_value=f"{new_bat_kwh:.0f} kWh",
            engineering_rationale="Extends autonomous backup duration for critical safety and refrigeration loads.",
        ),
        ResilienceUpgradeChange(
            parameter="Battery Inverter Rating (max charge/discharge kW)",
            baseline_value=f"{baseline.battery.max_discharge_kw:.0f} kW",
            improved_value=f"{new_bat_kw:.0f} kW",
            engineering_rationale="Supports faster pre-charging ahead of faults and carries higher essential heating loads.",
        ),
        ResilienceUpgradeChange(
            parameter="Pre-Event Initial SOC (soc_init_fraction)",
            baseline_value=f"{baseline.battery.soc_init_fraction * 100:.0f}%",
            improved_value=f"{new_init_soc * 100:.0f}%",
            engineering_rationale="Starts peak festival operations near full reserve with zero extra hardware cost.",
        ),
    )
    return improved, changes


def _generate_recommendations(dimensions: tuple[DimensionScore, ...]) -> tuple[PassportRecommendation, ...]:
    action_map: dict[str, tuple[str, str]] = {
        "CRITICAL_LOAD_COVERAGE": (
            "Mandate automated LP pre-charging when storm or outage risk alerts trigger; isolate Zone E circuits on a dedicated backup feeder.",
            "Eliminates critical-load unserved energy during peak outages.",
        ),
        "TOTAL_UNSERVED_ENERGY": (
            "Expand combined generation + storage headroom (+20–30 kW peak or +120 kWh BESS) to absorb simultaneous cold wave and derating.",
            "Cuts essential-load shortfalls during compound crises.",
        ),
        "GENERATOR_FAILURE_PERFORMANCE": (
            "Keep an N+1 mobile standby genset (30–60 kW) on transfer switch or raise pre-event battery SOC to 90%.",
            "Maintains critical safety, CCTV, and cold-chain continuity during a 5-hour outage.",
        ),
        "BATTERY_BACKUP_CAPABILITY": (
            "Raise initial SOC reserve target from 65% to 90% and consider a 360 kWh insulated battery container for winter cold-soak margin.",
            "Increases autonomous critical-load backup time toward the 4-hour resilience benchmark.",
        ),
        "WEATHER_STRESS_PERFORMANCE": (
            "Add tent vestibule curtains / thermal setback policies (50% heater setback during extreme cold peaks) to curb electric heating spikes.",
            "Reduces cold-wave peak demand and protects essential cooking/heating loads.",
        ),
        "RECOVERY_PERFORMANCE": (
            "Pre-program priority restoration relays (P1→P2→P3→P4) with a 10 kW spinning reserve buffer to prevent secondary trips.",
            "Shortens restoration timeline and prevents breaker re-tripping.",
        ),
        "FLEXIBLE_LOAD_MANAGEMENT": (
            "Designate decorative lighting and stage effects on remotely switchable smart sub-panels for rapid non-disruptive curtailment.",
            "Provides a responsive demand-side cushion during sudden supply drops.",
        ),
        "ZONE_LEVEL_VULNERABILITY": (
            "Rebalance heavy thermal loads across sub-feeders and monitor Zones A and E continuously during evening peaks (17:00–22:00).",
            "Lowers worst-zone outage concentration and improves visitor safety equity.",
        ),
    }

    recs: list[PassportRecommendation] = []
    for dim in sorted(dimensions, key=lambda d: d.score):
        rec_text, impact = action_map[dim.dimension_id]
        if dim.score < 65.0:
            priority = "HIGH"
        elif dim.score < 85.0:
            priority = "MEDIUM"
        else:
            priority = "LOW"
        if dim.score < 92.0 or len(recs) < 3:
            recs.append(
                PassportRecommendation(
                    priority=priority,
                    dimension_id=dim.dimension_id,
                    dimension_name=dim.name,
                    current_score=dim.score,
                    recommendation=rec_text,
                    expected_impact=impact,
                )
            )
    return tuple(recs[:6])


_PASSPORT_CACHE: dict[str, ResiliencePassport] = {}


def assess_configuration(
    config: FestivalConfig,
    label: str = "BASELINE",
) -> ConfigurationAssessment:
    """Run orthogonal stress tests and compute the 8-dimension Energy Resilience Passport."""
    presets = {p.scenario_id: p for p in get_scenario_presets()}
    # Run baseline once per config and skip LP recovery where only rule-based outputs are scored.
    shared_baseline_sim = run_simulation(config, dispatch_mode=DispatchMode.RULE_BASED)

    gen_fail = run_scenario_analysis(
        config,
        presets["GENERATOR_FAILURE"],
        baseline_sim=shared_baseline_sim,
        run_lp_recovery=True,
    )
    compound = run_scenario_analysis(
        config,
        presets["COMPOUND_CRISIS"],
        baseline_sim=shared_baseline_sim,
        run_lp_recovery=True,
    )
    cold_wave = run_scenario_analysis(
        config,
        presets["COLD_WAVE"],
        baseline_sim=shared_baseline_sim,
        run_lp_recovery=False,
    )
    solar_red = run_scenario_analysis(
        config,
        presets["SOLAR_REDUCTION"],
        baseline_sim=shared_baseline_sim,
        run_lp_recovery=False,
    )
    heater_surge = run_scenario_analysis(
        config,
        presets["HEATER_SURGE"],
        baseline_sim=shared_baseline_sim,
        run_lp_recovery=False,
    )

    # 1. Critical-Load Coverage (0.22) — worst-case LP-recovered critical protection
    cov_crit_gen_lp = gen_fail.recovered_simulation.kpis.critical_service_fraction
    cov_crit_comp_lp = compound.recovered_simulation.kpis.critical_service_fraction
    s_crit = _clamp_score(100.0 * min(cov_crit_gen_lp, cov_crit_comp_lp))

    # 2. Total Unserved Energy (0.15) — COMPOUND_CRISIS disrupted rule-based only (no double-count with #3)
    comp_dem = max(1e-6, compound.disrupted_simulation.kpis.total_demand_kwh)
    comp_unsv_rb = compound.disrupted_simulation.kpis.total_unserved_kwh
    s_unsv = _clamp_score(100.0 * max(0.0, 1.0 - comp_unsv_rb / (0.20 * comp_dem)))

    # 3. Generator Failure Performance (0.18) — 17-22h outage rule-based survival
    gen_dem = max(1e-6, gen_fail.disrupted_simulation.kpis.total_demand_kwh)
    gen_crit_rb = gen_fail.disrupted_simulation.kpis.critical_service_fraction
    gen_unsv_rb = gen_fail.disrupted_simulation.kpis.total_unserved_kwh
    s_gen = _clamp_score(
        100.0 * (0.60 * gen_crit_rb + 0.40 * max(0.0, 1.0 - gen_unsv_rb / (0.35 * gen_dem)))
    )

    # 4. Battery Backup Capability (0.12) — hours of autonomous critical-load coverage above SOC_min
    usable_reserve_kwh = config.battery.reserve_energy_above_min_kwh * config.battery.discharge_efficiency
    crit_peak_kw = max(1e-6, config.critical_rated_load_kw)
    autonomy_hours = usable_reserve_kwh / crit_peak_kw
    s_bat = _clamp_score(100.0 * min(1.0, autonomy_hours / 4.0))

    # 5. Weather Stress Performance (0.10) — isolated COLD_WAVE + SOLAR_REDUCTION
    cold_srv = cold_wave.disrupted_simulation.kpis.overall_service_fraction
    sol_srv = solar_red.disrupted_simulation.kpis.overall_service_fraction
    s_weather = _clamp_score(100.0 * (0.70 * cold_srv + 0.30 * sol_srv))

    # 6. Recovery Performance (0.09) — restoration completeness + recovery speed (no overlap with #1)
    tl = gen_fail.recovery_timeline
    restored_frac = (
        1.0
        if tl.total_curtailed_or_shed_loads == 0
        else len(tl.events) / tl.total_curtailed_or_shed_loads
    )
    recovery_duration_steps = (
        0
        if tl.total_curtailed_or_shed_loads == 0
        else (
            (tl.full_restoration_step - tl.recovery_start_step + 1)
            if tl.full_restoration_step is not None
            else config.steps
        )
    )
    time_to_recover_frac = max(0.0, 1.0 - min(1.0, recovery_duration_steps / float(config.steps)))
    s_recovery = _clamp_score(100.0 * (0.60 * min(1.0, restored_frac) + 0.40 * time_to_recover_frac))

    # 7. Flexible-Load Management (0.07) — sheddable cushion ratio & essential protection during heater surge
    flex_disc_peak = sum(
        ld.rated_peak_kw
        for ld in config.loads
        if ld.criticality in (LoadCriticality.FLEXIBLE, LoadCriticality.DISCRETIONARY)
    )
    peak_dem_kw = max(1e-6, cold_wave.baseline_simulation.kpis.peak_demand_kw)
    flex_cushion_ratio = min(1.0, flex_disc_peak / (0.25 * peak_dem_kw))
    ess_dem_surge = sum(
        ls.demand_kwh
        for ls in heater_surge.disrupted_simulation.load_summaries
        if ls.criticality == LoadCriticality.ESSENTIAL
    )
    ess_protect_surge = (
        1.0
        if ess_dem_surge <= 1e-6
        else max(
            0.0,
            1.0 - heater_surge.disrupted_simulation.kpis.essential_unserved_kwh / ess_dem_surge,
        )
    )
    s_flex = _clamp_score(100.0 * flex_cushion_ratio * ess_protect_surge)

    # 8. Zone-Level Vulnerability (0.07) — worst-zone concentration under GENERATOR_FAILURE
    vzones = gen_fail.vulnerable_zones
    safe_zones = sum(1 for vz in vzones if vz.severity in ("NOMINAL", "MODERATE"))
    total_zone_unsv = sum(vz.unserved_kwh for vz in vzones)
    worst_share = 0.0 if total_zone_unsv <= 1e-4 else max(vz.unserved_kwh for vz in vzones) / total_zone_unsv
    s_zone = _clamp_score(100.0 * (0.50 * (safe_zones / 5.0) + 0.50 * (1.0 - worst_share)))

    # Construct exact weighted dimensions (weights sum to 1.00)
    raw_dims = [
        (
            "CRITICAL_LOAD_COVERAGE",
            "Critical-Load Coverage",
            0.22,
            s_crit,
            "GENERATOR_FAILURE & COMPOUND_CRISIS (LP-recovered)",
            "100 × min(crit_cov_genfail_lp, crit_cov_compound_lp)",
            f"GenFail LP {cov_crit_gen_lp * 100:.1f}%, Compound LP {cov_crit_comp_lp * 100:.1f}%",
            "Assumes 24-hour perfect foresight in LP optimisation; real faults carry forecast uncertainty.",
        ),
        (
            "TOTAL_UNSERVED_ENERGY",
            "Total Unserved Energy",
            0.15,
            s_unsv,
            "COMPOUND_CRISIS (disrupted rule-based)",
            "100 × max(0, 1 − unserved_kwh / (0.20 × demand_kwh))",
            f"{comp_unsv_rb:.1f} kWh unserved out of {comp_dem:.1f} kWh demand",
            "Linear kWh normalization; excludes GENERATOR_FAILURE to avoid double-counting Dimension 3.",
        ),
        (
            "GENERATOR_FAILURE_PERFORMANCE",
            "Generator Failure Performance",
            0.18,
            s_gen,
            "GENERATOR_FAILURE (17:00–22:00 outage, rule-based)",
            "100 × (0.60 × crit_cov_rb + 0.40 × max(0, 1 − unsv_rb / (0.35 × dem)))",
            f"Crit cov {gen_crit_rb * 100:.1f}%, unserved {gen_unsv_rb:.1f} kWh",
            "Evaluates one 5-hour peak outage window rather than sweeping all start times.",
        ),
        (
            "BATTERY_BACKUP_CAPABILITY",
            "Battery Backup Capability",
            0.12,
            s_bat,
            "Static asset reserve above SOC_min",
            "100 × min(1, ((SOC_init − SOC_min) × C × η_dis) / (crit_peak × 4 h))",
            f"{usable_reserve_kwh:.1f} kWh eff. reserve = {autonomy_hours:.2f} h at {crit_peak_kw:.0f} kW",
            "Does not model dynamic sub-zero lithium cell derating beyond configured capacity.",
        ),
        (
            "WEATHER_STRESS_PERFORMANCE",
            "Weather Stress Performance",
            0.10,
            s_weather,
            "COLD_WAVE (−12 °C) & SOLAR_REDUCTION",
            "100 × (0.70 × cold_service_frac + 0.30 × solar_service_frac)",
            f"Cold wave {cold_srv * 100:.1f}%, solar storm {sol_srv * 100:.1f}%",
            "Covers thermal & irradiance shocks only; omits wind load and icing hazards.",
        ),
        (
            "RECOVERY_PERFORMANCE",
            "Recovery Performance",
            0.09,
            s_recovery,
            "GENERATOR_FAILURE priority restoration timeline",
            "100 × (0.60 × restored_load_frac + 0.40 × (1 − recovery_steps / 96))",
            f"{len(tl.events)}/{tl.total_curtailed_or_shed_loads} loads restored in {recovery_duration_steps} step(s)",
            "Does not model manual crew switching delays or physical breaker diagnostics.",
        ),
        (
            "FLEXIBLE_LOAD_MANAGEMENT",
            "Flexible-Load Management",
            0.07,
            s_flex,
            "HEATER_SURGE & nameplate tier mix",
            "100 × min(1, flex_disc_kw / (0.25 × peak_kw)) × ess_protect_surge",
            f"{flex_disc_peak:.0f} kW sheddable cushion vs {peak_dem_kw:.1f} kW peak",
            "Measures technical shedding headroom only, not visitor comfort or stall revenue.",
        ),
        (
            "ZONE_LEVEL_VULNERABILITY",
            "Zone-Level Vulnerability",
            0.07,
            s_zone,
            "GENERATOR_FAILURE zone impact spread",
            "100 × (0.50 × (safe_zones / 5) + 0.50 × (1 − worst_zone_unsv_share))",
            f"{safe_zones}/5 zones nominal/moderate, worst share {worst_share * 100:.1f}%",
            "Weights zones equally regardless of crowd density or evacuation geometry.",
        ),
    ]

    dimensions = tuple(
        DimensionScore(
            dimension_id=did,
            name=name,
            weight=weight,
            score=score,
            weighted_contribution=round(score * weight, 4),
            source_scenarios=src,
            formula=formula,
            inputs_summary=inputs_sum,
            limitation=lim,
            status=_status_from_score(score),  # type: ignore[arg-type]
        )
        for did, name, weight, score, src, formula, inputs_sum, lim in raw_dims
    )

    overall_score = round(sum(d.score * d.weight for d in dimensions), 2)
    recommendations = _generate_recommendations(dimensions)
    config_hash = config.provenance.input_hash or compute_deterministic_hash(config)

    return ConfigurationAssessment(
        label=label,  # type: ignore[arg-type]
        config_name=config.name,
        config_hash=config_hash,
        generator_rated_kw=config.generator.rated_power_kw,
        battery_capacity_kwh=config.battery.usable_capacity_kwh,
        battery_max_power_kw=config.battery.max_discharge_kw,
        battery_init_soc_fraction=config.battery.soc_init_fraction,
        solar_nameplate_kwp=config.solar_pv.nameplate_kwp,
        overall_score=overall_score,
        grade=_grade_from_score(overall_score),
        dimensions=dimensions,
        recommendations=recommendations,
        generator_failure_critical_cov_rb=gen_crit_rb,
        generator_failure_critical_cov_lp=cov_crit_gen_lp,
        generator_failure_unserved_rb_kwh=gen_unsv_rb,
        compound_unserved_rb_kwh=comp_unsv_rb,
        compound_unserved_lp_kwh=compound.recovered_simulation.kpis.total_unserved_kwh,
        cold_wave_flex_curt_kwh=cold_wave.disrupted_simulation.kpis.flexible_curtailment_kwh,
        battery_autonomy_hours=round(autonomy_hours, 2),
    )


def generate_resilience_passport(
    baseline: FestivalConfig,
    use_cache: bool = True,
) -> ResiliencePassport:
    """Generate a complete Resilience Passport comparing Baseline vs Improved config."""
    hash_before = baseline.provenance.input_hash or compute_deterministic_hash(baseline)
    if use_cache and hash_before in _PASSPORT_CACHE:
        return _PASSPORT_CACHE[hash_before]

    baseline_assessment = assess_configuration(baseline, label="BASELINE")
    improved_cfg, changes = build_improved_config(baseline)
    improved_assessment = assess_configuration(improved_cfg, label="IMPROVED")

    hash_after = compute_deterministic_hash(
        baseline.model_copy(
            update={"provenance": baseline.provenance.model_copy(update={"input_hash": None})}
        )
    )
    isolated = hash_before == hash_after

    dim_deltas = {
        b.dimension_id: round(i.score - b.score, 2)
        for b, i in zip(baseline_assessment.dimensions, improved_assessment.dimensions, strict=True)
    }
    score_delta = round(improved_assessment.overall_score - baseline_assessment.overall_score, 2)

    exec_summary = (
        f"Baseline scored {baseline_assessment.overall_score:.1f}/100 (Grade "
        f"{baseline_assessment.grade}); the proposed resilience upgrade lifts the score to "
        f"{improved_assessment.overall_score:.1f}/100 (Grade {improved_assessment.grade}, "
        f"{score_delta:+.1f} pts), cutting rule-based compound crisis unserved energy from "
        f"{baseline_assessment.compound_unserved_rb_kwh:.1f} kWh to "
        f"{improved_assessment.compound_unserved_rb_kwh:.1f} kWh and extending critical battery "
        f"autonomy from {baseline_assessment.battery_autonomy_hours:.2f} h to "
        f"{improved_assessment.battery_autonomy_hours:.2f} h."
    )

    passport_id = f"FG-PASSPORT-{baseline.festival_id}-{hash_before[:8].upper()}"

    passport = ResiliencePassport(
        passport_id=passport_id,
        festival_id=baseline.festival_id,
        festival_name=baseline.name,
        methodology_summary=(
            "Weighted 8-dimension deterministic scoring framework (weights sum to 1.00) mapping "
            "each dimension to orthogonal stress-test scenarios and physical asset reserves to "
            "avoid double-counting related outage metrics."
        ),
        baseline_config_isolated=isolated,
        baseline=baseline_assessment,
        improved=improved_assessment,
        score_delta=score_delta,
        upgrade_changes=changes,
        dimension_deltas=dim_deltas,
        executive_summary=exec_summary,
        provenance=ProvenanceMeta(
            classification=DataProvenance.SIMULATED_RESULT,
            is_synthetic=baseline.provenance.is_synthetic,
            source_note=(
                "Prototype Energy Resilience Passport computed from synthetic simulations. "
                "Not an electrical safety certification."
            ),
            input_hash=hash_before,
        ),
    )
    if use_cache:
        _PASSPORT_CACHE[hash_before] = passport
    return passport
