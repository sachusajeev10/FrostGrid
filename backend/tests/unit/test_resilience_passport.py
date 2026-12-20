"""Unit tests for FrostGrid's Energy Resilience Passport scoring and comparison."""

import pytest

from frostgrid.config import load_festival_config_json
from frostgrid.services.resilience import generate_resilience_passport


def test_resilience_passport_weights_formulas_and_disclaimer() -> None:
    baseline = load_festival_config_json()
    passport = generate_resilience_passport(baseline)

    assert passport.baseline_config_isolated is True
    assert "NOT a certified electrical safety" in passport.certification_notice
    assert passport.provenance.is_synthetic is True

    for assessment in (passport.baseline, passport.improved):
        assert len(assessment.dimensions) == 8
        assert sum(d.weight for d in assessment.dimensions) == pytest.approx(1.0)
        recomputed = sum(d.score * d.weight for d in assessment.dimensions)
        assert assessment.overall_score == pytest.approx(recomputed, abs=0.05)
        for dim in assessment.dimensions:
            assert 0.0 <= dim.score <= 100.0
            assert len(dim.formula) > 5
            assert len(dim.inputs_summary) > 5
            assert len(dim.limitation) > 10
            assert len(dim.source_scenarios) > 5


def test_improved_configuration_strictly_outperforms_baseline() -> None:
    baseline = load_festival_config_json()
    orig_hash = baseline.provenance.input_hash

    passport = generate_resilience_passport(baseline)

    assert passport.improved.overall_score > passport.baseline.overall_score
    assert passport.score_delta == pytest.approx(
        passport.improved.overall_score - passport.baseline.overall_score, abs=0.02
    )
    assert passport.improved.battery_autonomy_hours > passport.baseline.battery_autonomy_hours
    assert passport.improved.compound_unserved_rb_kwh <= passport.baseline.compound_unserved_rb_kwh
    assert len(passport.upgrade_changes) >= 3
    assert len(passport.baseline.recommendations) >= 1

    # Baseline untouched
    assert baseline.provenance.input_hash == orig_hash
    assert baseline.generator.rated_power_kw == pytest.approx(150.0)
    assert baseline.battery.usable_capacity_kwh == pytest.approx(240.0)


def test_passport_is_deterministic() -> None:
    baseline = load_festival_config_json()
    p1 = generate_resilience_passport(baseline)
    p2 = generate_resilience_passport(baseline)
    assert p1.model_dump(mode="json") == p2.model_dump(mode="json")
