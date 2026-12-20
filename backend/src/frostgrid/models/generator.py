"""Primary festival generator capacity envelope and fuel-consumption model."""

from dataclasses import dataclass

import numpy as np

from frostgrid.core.constants import DT_HOURS
from frostgrid.schemas.festival import GeneratorAsset


@dataclass(frozen=True)
class GeneratorLimits:
    """96-step available generator capacity bounds (kW)."""

    max_available_kw: np.ndarray
    min_stable_if_online_kw: np.ndarray
    availability_mask: np.ndarray


@dataclass(frozen=True)
class GeneratorStepResult:
    """Single-step generator dispatch outcome and fuel proxy."""

    available_kw: float
    min_stable_kw: float
    output_kw: float
    online: bool
    fuel_l: float
    clamped_to_max: bool
    raised_to_min_stable: bool


def evaluate_generator_limits(generator: GeneratorAsset) -> GeneratorLimits:
    """Compute time-varying generator upper and minimum-stable-load bounds (kW).

    Enforces `startup_delay_steps` after any offline (0.0) -> available (>0.0)
    transition so the generator cannot instantly resume full output post-outage.
    """
    raw_availability = np.asarray(generator.availability_mask, dtype=np.float64)
    effective_availability = raw_availability.copy()

    delay = generator.startup_delay_steps
    if delay > 0:
        n_steps = raw_availability.shape[0]
        i = 1
        while i < n_steps:
            if raw_availability[i - 1] <= 0.0 and raw_availability[i] > 0.0:
                end = min(n_steps, i + delay)
                effective_availability[i:end] = 0.0
                i = end
            else:
                i += 1

    max_avail = generator.rated_power_kw * effective_availability
    min_stable = np.where(
        effective_availability > 0.0,
        np.minimum(generator.min_stable_load_kw, max_avail),
        0.0,
    )
    return GeneratorLimits(
        max_available_kw=max_avail,
        min_stable_if_online_kw=min_stable,
        availability_mask=effective_availability,
    )


def dispatch_generator_step(
    generator: GeneratorAsset,
    requested_kw: float,
    availability_fraction: float,
    dt_hours: float = DT_HOURS,
    enforce_min_stable: bool = True,
) -> GeneratorStepResult:
    """Apply generator availability, rated cap, and optional min-stable-load floor.

    Fuel proxy (litres consumed in one interval):
        fuel_l = (no_load_fuel_l_per_hr + fuel_rate_l_per_kwh * P_gen) * dt_hours   if online
               = 0.0                                                                if offline
    """
    available_kw = max(0.0, generator.rated_power_kw * availability_fraction)
    min_stable_kw = (
        min(generator.min_stable_load_kw, available_kw) if availability_fraction > 0.0 else 0.0
    )

    if available_kw <= 0.0 or requested_kw <= 0.0:
        return GeneratorStepResult(
            available_kw=available_kw,
            min_stable_kw=min_stable_kw,
            output_kw=0.0,
            online=False,
            fuel_l=0.0,
            clamped_to_max=False,
            raised_to_min_stable=False,
        )

    output_kw = requested_kw
    clamped_to_max = False
    raised_to_min_stable = False

    if output_kw > available_kw:
        output_kw = available_kw
        clamped_to_max = True

    if enforce_min_stable and output_kw < min_stable_kw:
        output_kw = min_stable_kw
        raised_to_min_stable = True

    fuel_l = (generator.no_load_fuel_l_per_hr + generator.fuel_rate_l_per_kwh * output_kw) * dt_hours

    return GeneratorStepResult(
        available_kw=available_kw,
        min_stable_kw=min_stable_kw,
        output_kw=output_kw,
        online=output_kw > 0.0,
        fuel_l=fuel_l,
        clamped_to_max=clamped_to_max,
        raised_to_min_stable=raised_to_min_stable,
    )
