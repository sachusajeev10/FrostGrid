"""Regression tests proving every targeted engineering review fix."""

import math
from decimal import Decimal

import pytest

from frostgrid.config import load_festival_config_json
from frostgrid.core.enums import LoadCriticality
from frostgrid.engine.microgrid import allocate_loads_by_priority
from frostgrid.engine.optimisation import optimise_dispatch
from frostgrid.engine.scenario import get_scenario_presets, run_scenario_analysis
from frostgrid.engine.simulation import run_simulation
from frostgrid.main import _get_allowed_origins
from frostgrid.models.generator import evaluate_generator_limits
from frostgrid.services.resilience import generate_resilience_passport
from frostgrid.services.storage import InMemoryRunStore, _to_decimal


def test_h1_heater_surge_does_not_leak_outside_window() -> None:
    baseline = load_festival_config_json()
    presets = {p.scenario_id: p for p in get_scenario_presets()}
    spec = presets["HEATER_SURGE"]
    assert spec.heater_surge_window is not None
    w_start, w_end = spec.heater_surge_window.start_step, spec.heater_surge_window.end_step

    res = run_scenario_analysis(baseline, spec, run_lp_recovery=False)
    for step in range(baseline.steps):
        base_heat = res.baseline_simulation.steps[step].heating_demand_kw
        surge_heat = res.disrupted_simulation.steps[step].heating_demand_kw
        if step < w_start or step >= w_end:
            assert surge_heat == pytest.approx(base_heat, abs=1e-9), (
                f"Heater surge leaked to step {step}: {surge_heat} != {base_heat}"
            )
    # Strictly higher inside active peak window
    assert res.disrupted_simulation.steps[72].heating_demand_kw > (
        res.baseline_simulation.steps[72].heating_demand_kw
    )


def test_h3_rule_based_respects_bus_throughput_cap_and_flags_min_stable() -> None:
    baseline = load_festival_config_json()
    # Restrict bus throughput to 90 kW (well below peak 142.6 kW)
    tight_bus = baseline.bus.model_copy(update={"max_throughput_kw": 90.0})
    tight_cfg = baseline.model_copy(update={"bus": tight_bus}).with_input_hash()
    sim = run_simulation(tight_cfg)

    for s in sim.steps:
        assert s.bus_throughput_kw <= 90.0 + 1e-6
        assert s.bus_overload_kw == pytest.approx(0.0, abs=1e-6)
    assert sim.kpis.bus_overload_steps == 0
    assert sim.kpis.total_unserved_kwh + sim.kpis.flexible_curtailment_kwh > 0.0

    # Force small battery charge/discharge cap so generator must run below min stable (25 kW)
    full_bat = baseline.battery.model_copy(
        update={
            "soc_init_fraction": 0.95,
            "max_charge_kw": 5.0,
            "max_discharge_kw": 5.0,
        }
    )
    small_gen_loads = tuple(
        ld.model_copy(
            update={
                "rated_peak_kw": 1.0,
                "base_load_kw": 1.0,
                "temp_sensitivity_kw_per_c": 0.0,
                "active_schedule_fraction": tuple(1.0 for _ in range(96)),
            }
        )
        for ld in baseline.loads
    )
    min_cfg = baseline.model_copy(
        update={"battery": full_bat, "loads": small_gen_loads}
    ).with_input_hash()
    min_sim = run_simulation(min_cfg)
    assert any(s.generator_below_min_stable for s in min_sim.steps)


def test_h4_storage_festival_id_and_decimal_conversion() -> None:
    baseline = load_festival_config_json()
    presets = {p.scenario_id: p for p in get_scenario_presets()}
    res = run_scenario_analysis(baseline, presets["COLD_WAVE"], run_lp_recovery=False)

    store = InMemoryRunStore()
    item = store.save_scenario_run(res, job_id="job-123")
    assert item["festival_id"] == baseline.festival_id
    assert item["scenario_id"] == "COLD_WAVE"

    dec = _to_decimal(85.32491)
    assert isinstance(dec, Decimal)
    assert dec == Decimal("85.3249")


def test_h5_passport_cache_and_m3_non_overlapping_dimensions() -> None:
    baseline = load_festival_config_json()
    p1 = generate_resilience_passport(baseline, use_cache=True)
    p2 = generate_resilience_passport(baseline, use_cache=True)
    assert p1 is p2

    rec_dim = next(d for d in p1.baseline.dimensions if d.dimension_id == "RECOVERY_PERFORMANCE")
    assert "recovery_steps" in rec_dim.formula


def test_m1_allocate_loads_respects_sheddable_flag_within_tier() -> None:
    baseline = load_festival_config_json()
    flex_loads = [ld for ld in baseline.loads if ld.criticality == LoadCriticality.FLEXIBLE]
    assert len(flex_loads) >= 2
    protected_flex = flex_loads[0].model_copy(update={"sheddable": False})
    sheddable_flex = flex_loads[1].model_copy(update={"sheddable": True})

    allocs, flex_curt, _, _ = allocate_loads_by_priority(
        loads=(protected_flex, sheddable_flex),
        demands_kw=(10.0, 10.0),
        available_for_loads_kw=12.0,
    )
    assert flex_curt == pytest.approx(8.0)
    # Sheddable load takes the full 8 kW shed; non-sheddable stays at 10 kW
    assert allocs[0].served_kw == pytest.approx(10.0)
    assert allocs[1].served_kw == pytest.approx(2.0)


def test_m2_generator_startup_delay_enforced_after_outage() -> None:
    baseline = load_festival_config_json()
    mask = [1.0] * 96
    for i in range(40, 44):
        mask[i] = 0.0
    gen = baseline.generator.model_copy(
        update={"startup_delay_steps": 2, "availability_mask": tuple(mask)}
    )
    limits = evaluate_generator_limits(gen)

    # Steps 40..43 outage + steps 44..45 startup delay => 0.0 kW; step 46 back online!
    assert limits.max_available_kw[43] == 0.0
    assert limits.max_available_kw[44] == 0.0
    assert limits.max_available_kw[45] == 0.0
    assert limits.max_available_kw[46] == pytest.approx(gen.rated_power_kw)


def test_m4_env_cors_origins_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://frostgrid.amplifyapp.com, https://demo.example.com")
    origins = _get_allowed_origins()
    assert "https://frostgrid.amplifyapp.com" in origins
    assert "https://demo.example.com" in origins
    assert "http://localhost:5173" in origins


def test_l1_lp_audit_has_no_negative_zero() -> None:
    baseline = load_festival_config_json()
    res = optimise_dispatch(baseline, include_baseline_comparison=False)
    assert res.audit is not None
    for val in res.audit.model_dump().values():
        if isinstance(val, float) and val == 0.0:
            assert not math.copysign(1.0, val) < 0.0
