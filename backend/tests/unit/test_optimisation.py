"""Unit tests for FrostGrid's SciPy HiGHS LP constrained optimisation engine."""

import numpy as np
import pytest

from frostgrid.config import load_festival_config_json
from frostgrid.core.enums import LoadCriticality
from frostgrid.engine.optimisation import _audit_lp_solution, optimise_dispatch
from frostgrid.models.demand import evaluate_scheduled_demand
from frostgrid.models.generator import evaluate_generator_limits
from frostgrid.models.solar import evaluate_solar_generation
from frostgrid.models.weather import evaluate_weather
from frostgrid.schemas.festival import FestivalConfig


def _clone_with_outage(cfg: FestivalConfig, start_step: int, end_step: int, avail: float = 0.0) -> FestivalConfig:
    mask = list(cfg.generator.availability_mask)
    for i in range(start_step, end_step):
        mask[i] = avail
    return cfg.model_copy(
        update={
            "generator": cfg.generator.model_copy(update={"availability_mask": tuple(mask)})
        }
    ).with_input_hash()


def test_baseline_optimisation_optimal_verified_and_deterministic() -> None:
    cfg = load_festival_config_json()
    res_a = optimise_dispatch(cfg)
    res_b = optimise_dispatch(cfg)

    assert res_a.status == "OPTIMAL"
    assert res_a.constraints_verified is True
    assert res_a.audit is not None
    assert res_a.audit.all_passed is True
    assert res_a.audit.simultaneous_ch_dis_steps == 0
    assert res_a.audit.max_power_balance_residual_kw <= 1e-5
    assert res_a.audit.max_battery_dynamics_residual_kwh <= 1e-5
    assert res_a.audit.max_soc_violation_fraction <= 1e-5
    assert res_a.simulation_result is not None
    assert res_a.simulation_result.kpis.critical_service_fraction == pytest.approx(1.0)
    assert res_a.comparison is not None

    # Determinism check across repeated runs
    assert res_a.objective_value == pytest.approx(res_b.objective_value, abs=1e-9)
    assert res_a.dispatch_plan == res_b.dispatch_plan


def test_evening_outage_triggers_precharging_and_beats_rule_based() -> None:
    base_cfg = load_festival_config_json()
    orig_hash = base_cfg.provenance.input_hash

    # Generator outage during peak evening 17:00-22:00 (steps 68..88)
    crisis_cfg = _clone_with_outage(base_cfg, start_step=68, end_step=88, avail=0.0)
    res = optimise_dispatch(crisis_cfg)

    assert res.status == "OPTIMAL"
    assert res.constraints_verified is True
    assert res.audit is not None and res.audit.all_passed is True
    assert res.comparison is not None

    # LP must strictly improve total objective cost over myopic rule-based baseline
    assert res.comparison.total_objective_cost_delta_eur < 0.0
    # LP should protect at least as much (and here strictly more) critical load
    assert res.comparison.critical_coverage_delta_fraction >= 0.0
    assert res.comparison.unserved_energy_delta_kwh <= 0.0

    # Pre-charging explanation must be present ahead of the outage
    categories = {note.category for note in res.explanations}
    assert "PRE_CHARGING" in categories

    # Baseline config hash strictly untouched
    assert base_cfg.provenance.input_hash == orig_hash


def test_cold_wave_and_derate_sheds_in_priority_order() -> None:
    base_cfg = load_festival_config_json()
    cold_weather = base_cfg.weather.model_copy(
        update={"ambient_temp_c": tuple(-10.0 for _ in range(96))}
    )
    derated_gen = base_cfg.generator.model_copy(
        update={"availability_mask": tuple(0.60 for _ in range(96))}
    )
    stress_cfg = base_cfg.model_copy(
        update={"weather": cold_weather, "generator": derated_gen}
    ).with_input_hash()

    res = optimise_dispatch(stress_cfg)
    assert res.status == "OPTIMAL"
    assert res.constraints_verified is True
    assert res.simulation_result is not None

    sim = res.simulation_result
    disc_curt = sum(
        ls.flexible_curtailed_kwh
        for ls in sim.load_summaries
        if ls.criticality == LoadCriticality.DISCRETIONARY
    )
    assert disc_curt > 0.0
    # Under 60% gen (90 kW) + battery (60 kW), 25 kW critical loads remain 100% protected
    assert sim.kpis.critical_unserved_kwh == pytest.approx(0.0, abs=1e-5)
    assert sim.kpis.critical_service_fraction == pytest.approx(1.0)


def test_strict_critical_infeasible_case_reported_explicitly() -> None:
    base_cfg = load_festival_config_json()
    # Low initial SOC + 12-hour total generator outage + zero solar = physically infeasible
    depleted_bat = base_cfg.battery.model_copy(update={"soc_init_fraction": 0.16})
    no_solar = base_cfg.solar_pv.model_copy(update={"availability_mask": tuple(0.0 for _ in range(96))})
    infeas_cfg = base_cfg.model_copy(
        update={
            "battery": depleted_bat,
            "solar_pv": no_solar,
            "generator": base_cfg.generator.model_copy(
                update={"availability_mask": tuple(0.0 for _ in range(96))}
            ),
        }
    ).with_input_hash()

    res = optimise_dispatch(infeas_cfg, strict_critical_protection=True)

    assert res.status == "INFEASIBLE"
    assert res.constraints_verified is False
    assert res.simulation_result is None
    assert res.dispatch_plan is None
    assert any(n.category == "INFEASIBILITY" for n in res.explanations)


def test_comparison_deltas_are_arithmetically_exact() -> None:
    cfg = load_festival_config_json()
    res = optimise_dispatch(cfg, terminal_soc_target_fraction=0.50)

    assert res.status == "OPTIMAL"
    assert res.comparison is not None
    cmp = res.comparison
    assert cmp.operating_cost_delta_eur == pytest.approx(
        cmp.optimised.operating_cost_eur - cmp.baseline.operating_cost_eur
    )
    assert cmp.total_objective_cost_delta_eur == pytest.approx(
        cmp.optimised.total_objective_cost_eur - cmp.baseline.total_objective_cost_eur
    )
    assert cmp.generator_energy_delta_kwh == pytest.approx(
        cmp.optimised.generator_energy_kwh - cmp.baseline.generator_energy_kwh
    )
    assert cmp.battery_throughput_delta_kwh == pytest.approx(
        cmp.optimised.battery_throughput_kwh - cmp.baseline.battery_throughput_kwh
    )
    assert cmp.unserved_energy_delta_kwh == pytest.approx(
        cmp.optimised.total_unserved_kwh - cmp.baseline.total_unserved_kwh
    )
    assert cmp.flexible_curtailment_delta_kwh == pytest.approx(
        cmp.optimised.flexible_curtailment_kwh - cmp.baseline.flexible_curtailment_kwh
    )


def test_constraint_audit_catches_violated_solution() -> None:
    cfg = load_festival_config_json()
    w = evaluate_weather(cfg.weather)
    d = evaluate_scheduled_demand(cfg.loads, w, cfg.occupancy.occupancy_fraction)
    s = evaluate_solar_generation(cfg.solar_pv, w)
    g_lim = evaluate_generator_limits(cfg.generator)

    # Deliberately invalid zeros -> power balance & battery dynamics fail
    zeros = np.zeros(96)
    zero_loads = np.zeros((len(cfg.loads), 96))
    audit = _audit_lp_solution(
        config=cfg,
        demands=d.total_per_load_kw,
        gen_max=g_lim.max_available_kw,
        pv_avail=s.available_ac_kw,
        g=zeros,
        pv=zeros,
        ch=zeros,
        dis=zeros,
        e_end=zeros,
        flex_curt=zero_loads,
        unserved=zero_loads,
    )
    assert audit.all_passed is False
    assert audit.max_power_balance_residual_kw > 1.0
