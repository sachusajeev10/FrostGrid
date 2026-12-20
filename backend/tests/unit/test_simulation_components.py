"""Unit tests for each individual FrostGrid physical simulation component."""

import numpy as np
import pytest

from frostgrid.config import build_default_festival_config
from frostgrid.core.constants import DT_HOURS
from frostgrid.models.battery import BatteryModel
from frostgrid.models.demand import evaluate_scheduled_demand
from frostgrid.models.generator import dispatch_generator_step, evaluate_generator_limits
from frostgrid.models.heating import evaluate_heating_demand
from frostgrid.models.solar import evaluate_solar_generation
from frostgrid.models.weather import evaluate_weather


def test_weather_model_attenuation_and_cell_temp() -> None:
    cfg = build_default_festival_config()
    out = evaluate_weather(cfg.weather)

    assert out.ambient_temp_c.shape == (96,)
    assert out.effective_irradiance_wm2.shape == (96,)
    # Cloud attenuation strictly reduces positive raw irradiance
    daytime = out.raw_irradiance_wm2 > 0
    assert np.all(out.effective_irradiance_wm2[daytime] < out.raw_irradiance_wm2[daytime])
    assert np.all(out.effective_irradiance_wm2[~daytime] == 0.0)
    # Cell temp >= ambient temp when irradiated
    assert np.all(out.pv_cell_temp_c[daytime] > out.ambient_temp_c[daytime])
    # Heating degree-C is never negative
    assert np.all(out.heating_degree_c(10.0) >= 0.0)
    assert np.all(out.heating_degree_c(-10.0) == 0.0)


def test_heating_demand_increases_in_colder_weather() -> None:
    cfg = build_default_festival_config()
    mild_out = evaluate_weather(cfg.weather)
    colder_temps = tuple(t - 8.0 for t in cfg.weather.ambient_temp_c)
    cold_weather = cfg.weather.model_copy(update={"ambient_temp_c": colder_temps})
    cold_out = evaluate_weather(cold_weather)

    heat_mild = evaluate_heating_demand(cfg.loads, mild_out, cfg.occupancy.occupancy_fraction)
    heat_cold = evaluate_heating_demand(cfg.loads, cold_out, cfg.occupancy.occupancy_fraction)

    # Non-heating loads contribute exactly zero heating demand
    assert np.all(heat_mild.for_load("L06_TREE_DECOR_LIGHTS") == 0.0)
    assert np.all(heat_mild.for_load("L03_FOOD_COLD_CHAIN") == 0.0)
    # Heating demand strictly higher in colder weather for tent space heaters
    assert np.all(heat_cold.for_load("L01_TENT_SPACE_HEATING") > heat_mild.for_load("L01_TENT_SPACE_HEATING"))


def test_scheduled_demand_respects_peak_cap_and_zone_aggregation() -> None:
    cfg = build_default_festival_config()
    # Extreme -25 C cold wave to verify nameplate capping and explicit clip reporting
    extreme_weather = cfg.weather.model_copy(
        update={"ambient_temp_c": tuple(-25.0 for _ in range(96))}
    )
    w_out = evaluate_weather(extreme_weather)
    d_out = evaluate_scheduled_demand(cfg.loads, w_out, cfg.occupancy.occupancy_fraction)

    for idx, load in enumerate(cfg.loads):
        assert np.all(d_out.total_per_load_kw[idx] <= load.rated_peak_kw + 1e-9)
        assert np.all(d_out.total_per_load_kw[idx] >= 0.0)

    # Tent heater should hit its 45 kW nameplate cap during -25 C peak
    assert float(d_out.clipped_above_rating_kw[0].max()) > 0.0
    # Attribution identity: heating + scheduled == total
    assert np.allclose(
        d_out.total_heating_kw + d_out.total_scheduled_kw, d_out.total_demand_kw, atol=1e-9
    )
    # Zone sum equals total demand at every step
    zone_sum = sum(d_out.zone_demand_kw.values())
    assert np.allclose(zone_sum, d_out.total_demand_kw, atol=1e-9)


def test_solar_model_night_zero_cold_bonus_and_inverter_clip() -> None:
    cfg = build_default_festival_config()
    w_out = evaluate_weather(cfg.weather)
    s_out = evaluate_solar_generation(cfg.solar_pv, w_out)

    # Zero output overnight
    assert float(s_out.available_ac_kw[0]) == 0.0
    assert float(s_out.available_ac_kw[-1]) == 0.0
    # Positive winter midday generation under inverter cap
    midday_peak = float(s_out.available_ac_kw.max())
    assert 5.0 < midday_peak <= cfg.solar_pv.inverter_max_kw

    # Force high clear-sky irradiance to verify inverter clipping at 40 kW
    bright_weather = cfg.weather.model_copy(
        update={
            "ambient_temp_c": tuple(0.0 for _ in range(96)),
            "irradiance_wm2": tuple(1150.0 for _ in range(96)),
            "cloud_cover_fraction": tuple(0.0 for _ in range(96)),
        }
    )
    bright_out = evaluate_solar_generation(cfg.solar_pv, evaluate_weather(bright_weather))
    assert np.allclose(bright_out.available_ac_kw, cfg.solar_pv.inverter_max_kw)
    assert np.all(bright_out.clipped_by_inverter_kw > 0.0)

    # Zero availability produces zero output
    pv_off = cfg.solar_pv.model_copy(update={"availability_mask": tuple(0.0 for _ in range(96))})
    assert np.all(evaluate_solar_generation(pv_off, w_out).available_ac_kw == 0.0)


def test_generator_limits_clamping_min_stable_and_fuel() -> None:
    cfg = build_default_festival_config()
    gen = cfg.generator

    limits = evaluate_generator_limits(gen)
    assert np.all(limits.max_available_kw == gen.rated_power_kw)

    # Outage step -> 0 output, 0 fuel
    off = dispatch_generator_step(gen, requested_kw=80.0, availability_fraction=0.0)
    assert off.online is False
    assert off.output_kw == 0.0
    assert off.fuel_l == 0.0

    # Overload request -> clamped to rated 150 kW
    clamped = dispatch_generator_step(gen, requested_kw=200.0, availability_fraction=1.0)
    assert clamped.clamped_to_max is True
    assert clamped.output_kw == pytest.approx(150.0)
    expected_fuel = (gen.no_load_fuel_l_per_hr + gen.fuel_rate_l_per_kwh * 150.0) * DT_HOURS
    assert clamped.fuel_l == pytest.approx(expected_fuel)

    # Below min stable load -> raised to 25 kW
    raised = dispatch_generator_step(gen, requested_kw=10.0, availability_fraction=1.0)
    assert raised.raised_to_min_stable is True
    assert raised.output_kw == pytest.approx(25.0)


def test_battery_efficiency_losses_soc_bounds_and_mutual_exclusion() -> None:
    cfg = build_default_festival_config()
    bess = BatteryModel(cfg.battery, dt_hours=DT_HOURS)

    init_energy = bess.energy_kwh
    # Charge 40 kW for 15 min -> +10 kWh AC input, +9.4 kWh stored, 0.6 kWh loss
    r_ch = bess.step(charge_request_kw=40.0)
    assert r_ch.charge_kw == pytest.approx(40.0)
    assert r_ch.discharge_kw == 0.0
    assert r_ch.energy_end_kwh == pytest.approx(init_energy + 40.0 * DT_HOURS * 0.94)
    assert r_ch.loss_kw == pytest.approx(40.0 * (1.0 - 0.94))

    # Discharge 40 kW for 15 min -> -10 / 0.94 kWh stored
    before_dis = bess.energy_kwh
    r_dis = bess.step(discharge_request_kw=40.0)
    assert r_dis.discharge_kw == pytest.approx(40.0)
    assert r_dis.charge_kw == 0.0
    assert r_dis.energy_end_kwh == pytest.approx(before_dis - (40.0 / 0.94) * DT_HOURS)
    # Net energy after equal charge & discharge is strictly lower due to round-trip losses
    assert r_dis.energy_end_kwh < init_energy

    # Simultaneous request resolves mutually exclusively (net +10 kW charge)
    r_both = bess.step(charge_request_kw=25.0, discharge_request_kw=15.0)
    assert r_both.charge_kw == pytest.approx(10.0)
    assert r_both.discharge_kw == 0.0

    # Hammer charging until hitting exact SOC_max (never exceeds)
    for _ in range(40):
        step_res = bess.step(charge_request_kw=100.0)
    assert step_res.soc_end_fraction == pytest.approx(cfg.battery.soc_max_fraction)
    assert bess.max_charge_kw() == pytest.approx(0.0)

    # Hammer discharging until hitting exact SOC_min (never drops below)
    for _ in range(60):
        step_res = bess.step(discharge_request_kw=100.0)
    assert step_res.soc_end_fraction == pytest.approx(cfg.battery.soc_min_fraction)
    assert bess.max_discharge_kw() == pytest.approx(0.0)

    # Negative commands rejected
    with pytest.raises(ValueError, match="non-negative"):
        bess.step(charge_request_kw=-5.0)
