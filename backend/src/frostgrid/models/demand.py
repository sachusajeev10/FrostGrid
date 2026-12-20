"""Scheduled electrical load demand model combining base, occupancy, and heating terms."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from frostgrid.core.enums import ZoneId
from frostgrid.models.heating import HeatingDemandOutput, evaluate_heating_demand
from frostgrid.models.weather import WeatherModelOutput
from frostgrid.schemas.festival import ElectricalLoad


@dataclass(frozen=True)
class DemandModelOutput:
    """96-step disaggregated electrical demand (kW) across loads and zones."""

    load_ids: tuple[str, ...]
    zone_ids: tuple[ZoneId, ...]
    scheduled_non_heating_kw: np.ndarray  # shape: (n_loads, 96)
    heating_kw: np.ndarray  # shape: (n_loads, 96)
    total_per_load_kw: np.ndarray  # shape: (n_loads, 96) — capped at rated_peak_kw
    clipped_above_rating_kw: np.ndarray  # shape: (n_loads, 96)
    total_scheduled_kw: np.ndarray  # shape: (96,)
    total_heating_kw: np.ndarray  # shape: (96,)
    total_demand_kw: np.ndarray  # shape: (96,)
    zone_demand_kw: dict[ZoneId, np.ndarray]  # each shape: (96,)

    def for_load(self, load_id: str) -> np.ndarray:
        idx = self.load_ids.index(load_id)
        return self.total_per_load_kw[idx]


def evaluate_scheduled_demand(
    loads: Sequence[ElectricalLoad],
    weather: WeatherModelOutput,
    occupancy_fraction: Sequence[float],
    heating_output: HeatingDemandOutput | None = None,
) -> DemandModelOutput:
    """Compute scheduled non-heating demand plus heating demand capped at rated_peak_kw.

    For each load l and step t:
        headroom_l = max(0, P_peak,l - P_base,l)
        If alpha_l == 0 (pure non-heating load):
            P_sched,l(t) = s_l(t) * (P_base,l + headroom_l * ((1 - beta_l) + beta_l * occ(t)))
        If alpha_l > 0 (load with electric heating component):
            P_sched,l(t) = s_l(t) * (P_base,l + beta_l * headroom_l * occ(t))
        P_raw,l(t)   = P_sched,l(t) + P_heat,l(t)
        P_total,l(t) = min(P_peak,l, P_raw,l(t))

    If capping occurs under extreme cold, clipped_above_rating_kw records the saturated
    portion explicitly.
    """
    if heating_output is None:
        heating_output = evaluate_heating_demand(loads, weather, occupancy_fraction)

    occ = np.asarray(occupancy_fraction, dtype=np.float64)
    n_loads = len(loads)
    n_steps = occ.shape[0]

    scheduled = np.zeros((n_loads, n_steps), dtype=np.float64)
    heating = heating_output.per_load_heating_kw.copy()
    total = np.zeros((n_loads, n_steps), dtype=np.float64)
    clipped = np.zeros((n_loads, n_steps), dtype=np.float64)

    for idx, load in enumerate(loads):
        sched = np.asarray(load.active_schedule_fraction, dtype=np.float64)
        headroom = max(0.0, load.rated_peak_kw - load.base_load_kw)
        beta = load.occupancy_sensitivity_fraction

        if load.temp_sensitivity_kw_per_c == 0.0:
            util = (1.0 - beta) + beta * occ
            scheduled[idx] = sched * (load.base_load_kw + headroom * util)
        else:
            scheduled[idx] = sched * (load.base_load_kw + beta * headroom * occ)

        raw = scheduled[idx] + heating[idx]
        total[idx] = np.minimum(load.rated_peak_kw, np.maximum(0.0, raw))
        clipped[idx] = np.maximum(0.0, raw - load.rated_peak_kw)

    # Preserve exact attribution: heating + scheduled == total (attribute cap to heating first)
    effective_heating = np.maximum(0.0, heating - clipped)
    effective_scheduled = np.maximum(0.0, total - effective_heating)

    zone_demand_kw: dict[ZoneId, np.ndarray] = {z: np.zeros(n_steps, dtype=np.float64) for z in ZoneId}
    for idx, load in enumerate(loads):
        zone_demand_kw[load.zone_id] += total[idx]

    return DemandModelOutput(
        load_ids=tuple(ld.load_id for ld in loads),
        zone_ids=tuple(ZoneId),
        scheduled_non_heating_kw=effective_scheduled,
        heating_kw=effective_heating,
        total_per_load_kw=total,
        clipped_above_rating_kw=clipped,
        total_scheduled_kw=effective_scheduled.sum(axis=0),
        total_heating_kw=effective_heating.sum(axis=0),
        total_demand_kw=total.sum(axis=0),
        zone_demand_kw=zone_demand_kw,
    )
