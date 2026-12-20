"""Weather and visitor occupancy time-series schemas (96 x 15-minute intervals)."""

import math
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator

from frostgrid.core.constants import STEPS_PER_DAY
from frostgrid.schemas.common import ProvenanceMeta


def _validate_series(
    values: Sequence[float],
    field_name: str,
    min_value: float,
    max_value: float,
    expected_len: int = STEPS_PER_DAY,
) -> tuple[float, ...]:
    """Ensure a time series has exact length, finite floats, and lies within physical bounds."""
    if len(values) != expected_len:
        raise ValueError(
            f"{field_name} must contain exactly {expected_len} entries, got {len(values)}."
        )
    for idx, val in enumerate(values):
        if not math.isfinite(val):
            raise ValueError(f"{field_name}[{idx}] must be a finite number, got {val}.")
        if val < min_value or val > max_value:
            raise ValueError(
                f"{field_name}[{idx}]={val} is outside valid bounds [{min_value}, {max_value}]."
            )
    return tuple(float(v) for v in values)


class WeatherProfile(BaseModel):
    """24-hour winter weather boundary conditions sampled every 15 minutes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ambient_temp_c: tuple[float, ...] = Field(
        description="Ambient air temperature in degrees Celsius (96 steps)."
    )
    irradiance_wm2: tuple[float, ...] = Field(
        description="Plane-of-array solar irradiance in W/m^2 (96 steps)."
    )
    cloud_cover_fraction: tuple[float, ...] = Field(
        description="Cloud attenuation fraction in [0.0, 1.0], where 1.0 is dense overcast."
    )
    provenance: ProvenanceMeta

    @field_validator("ambient_temp_c")
    @classmethod
    def check_temp(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        return _validate_series(value, "ambient_temp_c", -40.0, 45.0)

    @field_validator("irradiance_wm2")
    @classmethod
    def check_irradiance(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        return _validate_series(value, "irradiance_wm2", 0.0, 1200.0)

    @field_validator("cloud_cover_fraction")
    @classmethod
    def check_cloud(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        return _validate_series(value, "cloud_cover_fraction", 0.0, 1.0)


class OccupancyProfile(BaseModel):
    """24-hour normalised visitor activity and operating phase labels."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occupancy_fraction: tuple[float, ...] = Field(
        description="Normalised visitor crowd level in [0.0, 1.0] (96 steps)."
    )
    event_phase_labels: tuple[str, ...] = Field(
        description="Human-readable market phase per interval (e.g., setup, opening, peak)."
    )
    provenance: ProvenanceMeta

    @field_validator("occupancy_fraction")
    @classmethod
    def check_occupancy(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        return _validate_series(value, "occupancy_fraction", 0.0, 1.0)

    @field_validator("event_phase_labels")
    @classmethod
    def check_labels(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != STEPS_PER_DAY:
            raise ValueError(
                f"event_phase_labels must contain exactly {STEPS_PER_DAY} entries, got {len(value)}."
            )
        return value
