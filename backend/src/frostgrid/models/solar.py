"""Weather-aware solar PV generation model with inverter clipping."""

from dataclasses import dataclass

import numpy as np

from frostgrid.models.weather import WeatherModelOutput
from frostgrid.schemas.festival import SolarPVAsset


@dataclass(frozen=True)
class SolarModelOutput:
    """96-step available solar PV AC output (kW) before any curtailment."""

    dc_raw_kw: np.ndarray
    available_ac_kw: np.ndarray
    clipped_by_inverter_kw: np.ndarray
    temp_correction_factor: np.ndarray


def evaluate_solar_generation(
    solar: SolarPVAsset,
    weather: WeatherModelOutput,
) -> SolarModelOutput:
    """Compute available AC solar PV output (kW) across all 96 intervals.

    Equations:
        f_temp(t)  = max(0, 1 - gamma * (T_cell(t) - T_stc))
        P_dc(t)    = P_kwp * (G_eff(t) / 1000) * f_temp(t) * eta_sys * availability(t)
        P_avail(t) = min(P_inv_max, max(0, P_dc(t)))

    Note: In cold winter air (T_cell < 25 C), f_temp slightly exceeds 1.0, reflecting
    improved crystalline silicon voltage efficiency at low temperatures.
    """
    availability = np.asarray(solar.availability_mask, dtype=np.float64)
    irradiance_ratio = weather.effective_irradiance_wm2 / 1000.0
    temp_factor = np.maximum(
        0.0,
        1.0 - solar.temp_derating_per_c * (weather.pv_cell_temp_c - solar.stc_temp_c),
    )

    dc_raw_kw = np.maximum(
        0.0,
        solar.nameplate_kwp * irradiance_ratio * temp_factor * solar.system_loss_factor * availability,
    )
    available_ac_kw = np.minimum(solar.inverter_max_kw, dc_raw_kw)
    clipped_kw = np.maximum(0.0, dc_raw_kw - solar.inverter_max_kw)

    return SolarModelOutput(
        dc_raw_kw=dc_raw_kw,
        available_ac_kw=available_ac_kw,
        clipped_by_inverter_kw=clipped_kw,
        temp_correction_factor=temp_factor,
    )
