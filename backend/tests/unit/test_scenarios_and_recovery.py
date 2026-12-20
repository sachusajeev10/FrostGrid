"""Unit tests for all 6 FrostGrid crisis scenarios, isolation, and priority recovery."""

import pytest

from frostgrid.config import load_festival_config_json
from frostgrid.core.constants import POWER_BALANCE_TOL_KW
from frostgrid.engine.scenario import apply_scenario, get_scenario_presets, run_scenario_analysis
from frostgrid.schemas.scenario import DisruptionWindow, ScenarioSpec


def test_all_six_presets_run_isolated_and_balanced() -> None:
    baseline = load_festival_config_json()
    presets = get_scenario_presets()
    assert len(presets) == 6
    preset_ids = {p.scenario_id for p in presets}
    assert preset_ids == {
        "COLD_WAVE",
        "HEATER_SURGE",
        "GENERATOR_FAILURE",
        "BATTERY_REDUCTION",
        "SOLAR_REDUCTION",
        "COMPOUND_CRISIS",
    }

    for spec in presets:
        res = run_scenario_analysis(baseline, spec)
        # Baseline config MUST remain strictly untouched
        assert res.baseline_isolated is True
        assert res.baseline_config_hash_before == res.baseline_config_hash_after
        assert res.scenario_config_hash != res.baseline_config_hash_before

        # Power balance holds across all 3 operating states
        assert res.baseline_simulation.kpis.max_abs_balance_residual_kw <= POWER_BALANCE_TOL_KW
        assert res.disrupted_simulation.kpis.max_abs_balance_residual_kw <= POWER_BALANCE_TOL_KW
        assert res.recovered_simulation.kpis.max_abs_balance_residual_kw <= POWER_BALANCE_TOL_KW
        assert res.recovered_status == "OPTIMAL"
        assert res.recovered_constraints_verified is True

        # Vulnerable zones covers all 5 zones
        assert len(res.vulnerable_zones) == 5
        # 3-state comparison has exact order
        assert [r.state_label for r in res.state_comparison] == [
            "BASELINE",
            "DISRUPTED",
            "RECOVERED",
        ]


def test_generator_failure_and_compound_crisis_show_impact_and_priority_recovery() -> None:
    baseline = load_festival_config_json()
    presets = {p.scenario_id: p for p in get_scenario_presets()}

    gen_res = run_scenario_analysis(baseline, presets["GENERATOR_FAILURE"])
    # Disrupted loses critical load; recovered LP protects 100%
    assert gen_res.disrupted_simulation.kpis.critical_unserved_kwh > 0.0
    assert gen_res.recovered_simulation.kpis.critical_unserved_kwh == pytest.approx(0.0, abs=1e-5)
    assert gen_res.recovery_requirements.additional_backup_power_kw > 0.0
    assert len(gen_res.recovery_timeline.events) > 0

    # Verify strict priority-rank ordering across simultaneous restoration step
    events = gen_res.recovery_timeline.events
    by_step: dict[int, list[int]] = {}
    for ev in events:
        by_step.setdefault(ev.step, []).append(ev.priority_rank)
    for ranks in by_step.values():
        assert ranks == sorted(ranks)

    # Compound crisis must drive strictly higher demand than baseline
    comp_res = run_scenario_analysis(baseline, presets["COMPOUND_CRISIS"])
    assert comp_res.disrupted_simulation.kpis.total_demand_kwh > gen_res.baseline_simulation.kpis.total_demand_kwh
    assert comp_res.vulnerable_zones[0].severity in ("CRITICAL", "HIGH")


def test_cold_wave_and_heater_surge_increase_heating_demand() -> None:
    baseline = load_festival_config_json()
    presets = {p.scenario_id: p for p in get_scenario_presets()}

    cold_res = run_scenario_analysis(baseline, presets["COLD_WAVE"])
    assert (
        cold_res.disrupted_simulation.kpis.heating_demand_kwh
        > cold_res.baseline_simulation.kpis.heating_demand_kwh
    )

    heater_res = run_scenario_analysis(baseline, presets["HEATER_SURGE"])
    assert (
        heater_res.disrupted_simulation.kpis.heating_demand_kwh
        > heater_res.baseline_simulation.kpis.heating_demand_kwh
    )


def test_battery_and_solar_reductions_modify_only_clone() -> None:
    baseline = load_festival_config_json()
    presets = {p.scenario_id: p for p in get_scenario_presets()}

    bat_cfg = apply_scenario(baseline, presets["BATTERY_REDUCTION"])
    assert bat_cfg.battery.usable_capacity_kwh < baseline.battery.usable_capacity_kwh
    assert baseline.battery.usable_capacity_kwh == pytest.approx(240.0)

    sol_res = run_scenario_analysis(baseline, presets["SOLAR_REDUCTION"])
    assert sol_res.disrupted_simulation.kpis.pv_available_kwh < sol_res.baseline_simulation.kpis.pv_available_kwh


def test_invalid_disruption_window_rejected() -> None:
    with pytest.raises(ValueError, match="strictly less than"):
        ScenarioSpec(
            scenario_id="CUSTOM",
            name="Bad Window",
            description="Should fail.",
            generator_availability_factor=0.0,
            generator_window=DisruptionWindow(start_step=50, end_step=40),
        )
