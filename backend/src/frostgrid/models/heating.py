"""Temperature-sensitive electrical heating demand model."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from frostgrid.models.weather import WeatherModelOutput
from frostgrid.schemas.festival import ElectricalLoad


@dataclass(frozen=True)
class HeatingDemandOutput:
    """96-step heating power demand (kW) per load and aggregated total."""

    load_ids: tuple[str, ...]
    per_load_heating_kw: np.ndarray  # shape: (n_loads, 96)
    total_heating_kw: np.ndarray  # shape: (96,)

    def for_load(self, load_id: str) -> np.ndarray:
        idx = self.load_ids.index(load_id)
        return self.per_load_heating_kw[idx]


def evaluate_heating_demand(
    loads: Sequence[ElectricalLoad],
    weather: WeatherModelOutput,
    occupancy_fraction: Sequence[float],
) -> HeatingDemandOutput:
    """Calculate weather- and occupancy-driven electrical heating demand (kW).

    For each load l and step t:
        P_heat,l(t) = schedule_l(t)
                      * alpha_l * max(0, T_ref,l - T_amb(t))
                      * ((1 - beta_l) + beta_l * occupancy(t))

    Loads with temp_sensitivity_kw_per_c == 0 contribute exactly 0 kW here.
    """
    occ = np.asarray(occupancy_fraction, dtype=np.float64)
    n_loads = len(loads)
    n_steps = occ.shape[0]
    matrix = np.zeros((n_loads, n_steps), dtype=np.float64)

    for idx, load in enumerate(loads):
        if load.temp_sensitivity_kw_per_c <= 0.0:
            continue
        sched = np.asarray(load.active_schedule_fraction, dtype=np.float64)
        temp_mult = (
            np.asarray(load.temp_sensitivity_multiplier_series, dtype=np.float64)
            if load.temp_sensitivity_multiplier_series is not None
            else 1.0
        )
        hdd = weather.heating_degree_c(load.temp_reference_c)
        occ_factor = (1.0 - load.occupancy_sensitivity_fraction) + (
            load.occupancy_sensitivity_fraction * occ
        )
        matrix[idx] = sched * load.temp_sensitivity_kw_per_c * temp_mult * hdd * occ_factor

    return HeatingDemandOutput(
        load_ids=tuple(ld.load_id for ld in loads),
        per_load_heating_kw=matrix,
        total_heating_kw=matrix.sum(axis=0),
    )
