"""Weather modelling component (temperature, cloud-attenuated irradiance, PV cell temp)."""

from dataclasses import dataclass

import numpy as np

from frostgrid.schemas.weather import WeatherProfile

# Standard Nominal Operating Cell Temperature (deg C) approximation for PV modules.
PV_NOCT_C: float = 45.0
# Dense overcast retains ~25% diffuse sky irradiance in winter conditions.
CLOUD_ATTENUATION_FACTOR: float = 0.75


@dataclass(frozen=True)
class WeatherModelOutput:
    """96-step derived weather boundary arrays used by demand and solar models."""

    ambient_temp_c: np.ndarray
    raw_irradiance_wm2: np.ndarray
    cloud_cover_fraction: np.ndarray
    effective_irradiance_wm2: np.ndarray
    pv_cell_temp_c: np.ndarray

    def heating_degree_c(self, temp_reference_c: float) -> np.ndarray:
        """Compute non-negative heating delta max(0, T_ref - T_amb) at every step."""
        return np.maximum(0.0, temp_reference_c - self.ambient_temp_c)


def evaluate_weather(weather: WeatherProfile) -> WeatherModelOutput:
    """Transform a validated WeatherProfile into physical NumPy arrays.

    Equations:
        G_eff(t) = G(t) * (1 - 0.75 * cloud_cover(t))
        T_cell(t) = T_amb(t) + ((NOCT - 20) / 800) * G_eff(t)
    """
    ambient_temp_c = np.asarray(weather.ambient_temp_c, dtype=np.float64)
    raw_irradiance_wm2 = np.asarray(weather.irradiance_wm2, dtype=np.float64)
    cloud_cover_fraction = np.asarray(weather.cloud_cover_fraction, dtype=np.float64)

    attenuation = 1.0 - CLOUD_ATTENUATION_FACTOR * cloud_cover_fraction
    effective_irradiance_wm2 = np.maximum(0.0, raw_irradiance_wm2 * attenuation)

    noct_coeff = (PV_NOCT_C - 20.0) / 800.0  # 0.03125 deg C per (W/m^2)
    pv_cell_temp_c = ambient_temp_c + noct_coeff * effective_irradiance_wm2

    return WeatherModelOutput(
        ambient_temp_c=ambient_temp_c,
        raw_irradiance_wm2=raw_irradiance_wm2,
        cloud_cover_fraction=cloud_cover_fraction,
        effective_irradiance_wm2=effective_irradiance_wm2,
        pv_cell_temp_c=pv_cell_temp_c,
    )
