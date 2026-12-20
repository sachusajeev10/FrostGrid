"""Integration & invariant tests for the full 96-step microgrid simulation engine."""

import pytest

from frostgrid.config import load_festival_config_json
from frostgrid.core.constants import POWER_BALANCE_TOL_KW, STEPS_PER_DAY
from frostgrid.core.enums import DataProvenance, DispatchMode, LoadCriticality
from frostgrid.engine.microgrid import allocate_loads_by_priority
from frostgrid.engine.simulation import run_simulation


def test_baseline_simulation_power_balance_and_energy_conservation() -> None:
    cfg = load_festival_config_json()
    result = run_simulation(cfg)

    assert len(result.steps) == STEPS_PER_DAY == 96
    assert len(result.zone_summaries) == 5
    assert len(result.load_summaries) == 12
    assert result.provenance.classification == DataProvenance.SIMULATED_RESULT
    assert result.provenance.is_synthetic is True
    assert result.provenance.input_hash == cfg.provenance.input_hash

    # Power balance verified at EVERY single 15-minute step
    assert result.kpis.max_abs_balance_residual_kw <= POWER_BALANCE_TOL_KW
    for s in result.steps:
        assert abs(s.balance_residual_kw) <= POWER_BALANCE_TOL_KW
        # Battery never charges and discharges simultaneously
        assert s.battery_charge_kw * s.battery_discharge_kw == 0.0
        # SOC stays strictly inside configured limits
        assert cfg.battery.soc_min_fraction - 1e-9 <= s.battery_soc_end_fraction <= cfg.battery.soc_max_fraction + 1e-9

    # Baseline festival serves 100% of critical loads
    assert result.kpis.critical_unserved_kwh == pytest.approx(0.0)
    assert result.kpis.critical_service_fraction == pytest.approx(1.0)

    # 24-hour energy conservation check
    supply_kwh = (
        result.kpis.generator_energy_kwh
        + result.kpis.pv_used_kwh
        + result.kpis.battery_discharged_kwh
        + result.kpis.flexible_curtailment_kwh
        + result.kpis.total_unserved_kwh
    )
    demand_kwh = result.kpis.total_demand_kwh + result.kpis.battery_charged_kwh
    assert supply_kwh == pytest.approx(demand_kwh, abs=1e-5)

    # Pandas DataFrame export matches 96 steps
    df = result.to_dataframe()
    assert len(df) == 96
    assert "total_demand_kw" in df.columns
    assert "balance_residual_kw" in df.columns


def test_simulation_is_deterministic() -> None:
    cfg = load_festival_config_json()
    run_a = run_simulation(cfg)
    run_b = run_simulation(cfg)

    assert run_a.model_dump(mode="json") == run_b.model_dump(mode="json")


def test_priority_allocation_separates_flexible_curtailment_and_unserved() -> None:
    cfg = load_festival_config_json()
    # Set every load to 10 kW (120 kW total: 30 CRITICAL, 20 ESSENTIAL, 40 FLEXIBLE, 30 DISCRETIONARY)
    demands = [10.0] * len(cfg.loads)

    # Supply = 80 kW -> shortfall 40 kW: sheds 30 DISCRETIONARY + 10 FLEXIBLE (zero unserved!)
    allocs, flex_curt, ess_unsv, crit_unsv = allocate_loads_by_priority(
        cfg.loads, demands, available_for_loads_kw=80.0
    )
    assert flex_curt == pytest.approx(40.0)
    assert ess_unsv == pytest.approx(0.0)
    assert crit_unsv == pytest.approx(0.0)
    for a in allocs:
        if a.criticality in (LoadCriticality.CRITICAL, LoadCriticality.ESSENTIAL):
            assert a.served_kw == pytest.approx(10.0)

    # Supply = 20 kW -> shortfall 100 kW: sheds all 70 flex/disc + 20 essential + 10 critical
    _, flex_curt2, ess_unsv2, crit_unsv2 = allocate_loads_by_priority(
        cfg.loads, demands, available_for_loads_kw=20.0
    )
    assert flex_curt2 == pytest.approx(70.0)
    assert ess_unsv2 == pytest.approx(20.0)
    assert crit_unsv2 == pytest.approx(10.0)


def test_extended_generator_outage_reports_shortages_and_preserves_baseline() -> None:
    baseline_cfg = load_festival_config_json()
    original_hash = baseline_cfg.provenance.input_hash

    # Outage across peak evening (16:00 - 23:00 -> steps 64..92)
    outage_mask = list(baseline_cfg.generator.availability_mask)
    for idx in range(64, 92):
        outage_mask[idx] = 0.0

    outage_cfg = baseline_cfg.model_copy(
        update={
            "generator": baseline_cfg.generator.model_copy(
                update={"availability_mask": tuple(outage_mask)}
            )
        }
    )

    outage_result = run_simulation(outage_cfg)

    # Power balance STILL holds exactly at every interval during outage
    assert outage_result.kpis.max_abs_balance_residual_kw <= POWER_BALANCE_TOL_KW
    # Extended evening outage must trigger explicit flexible curtailment & unserved load
    assert outage_result.kpis.flexible_curtailment_kwh > 0.0
    assert outage_result.kpis.total_unserved_kwh > 0.0
    assert outage_result.kpis.shortage_steps > 0
    # Baseline config remains completely unmutated
    assert baseline_cfg.provenance.input_hash == original_hash
    assert all(v == 1.0 for v in baseline_cfg.generator.availability_mask)


def test_optimised_mode_requires_dispatch_plan() -> None:
    cfg = load_festival_config_json()
    with pytest.raises(ValueError, match="dispatch_plan"):
        run_simulation(cfg, dispatch_mode=DispatchMode.OPTIMISED_LP)
