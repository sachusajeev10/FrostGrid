"""Festival microgrid topology, load, asset, and master configuration schemas."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from frostgrid.core.constants import (
    DT_HOURS,
    EXPECTED_LOAD_COUNT,
    EXPECTED_ZONE_COUNT,
    STEPS_PER_DAY,
)
from frostgrid.core.enums import AssetType, LoadCriticality, RelationshipType, ZoneId
from frostgrid.core.hashing import compute_deterministic_hash
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.weather import OccupancyProfile, WeatherProfile, _validate_series


class Zone(BaseModel):
    """A logical festival zone grouping related electrical loads."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    zone_id: ZoneId
    code: str = Field(min_length=1, max_length=2, description="Short display code (A-E).")
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    target_priority_note: str = Field(min_length=1)


class ElectricalLoad(BaseModel):
    """Representative electrical load with weather/occupancy demand parameters."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    load_id: str = Field(min_length=1)
    category: AssetType = Field(default=AssetType.LOAD)
    name: str = Field(min_length=1)
    zone_id: ZoneId
    criticality: LoadCriticality
    priority_rank: int = Field(
        ge=1,
        le=4,
        description="Explicit protection/restoration priority (1=highest, 4=lowest).",
    )
    rated_peak_kw: float = Field(gt=0.0, description="Nameplate maximum demand in kW.")
    base_load_kw: float = Field(ge=0.0, description="Always-on standby/base demand in kW.")
    temp_sensitivity_kw_per_c: float = Field(
        ge=0.0,
        description="Additional heating demand (kW) per deg C below temp_reference_c.",
    )
    temp_sensitivity_multiplier_series: tuple[float, ...] | None = Field(
        default=None,
        description=(
            "Optional 96-step multiplier applied exclusively per interval to "
            "temp_sensitivity_kw_per_c (prevents scenario surge leaks outside window)."
        ),
    )
    temp_reference_c: float = Field(
        default=10.0,
        ge=-20.0,
        le=30.0,
        description="Temperature threshold below which cold-driven load increases.",
    )
    occupancy_sensitivity_fraction: float = Field(
        ge=0.0,
        le=1.0,
        description="Fraction of variable demand scaled by visitor occupancy.",
    )
    operating_hours_label: str = Field(
        min_length=1,
        description="Human-readable summary of scheduled operating hours.",
    )
    active_schedule_fraction: tuple[float, ...] = Field(
        description="Scheduled operating multiplier in [0.0, 1.0] across 96 steps."
    )
    sheddable: bool = Field(
        description="Whether this load may be curtailed during non-catastrophic shortages."
    )
    min_restore_fraction: float = Field(
        default=1.0,
        gt=0.0,
        le=1.0,
        description="Minimum fraction of demand required when bringing the load back online.",
    )
    description: str = Field(min_length=1)

    @field_validator("active_schedule_fraction")
    @classmethod
    def check_schedule(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        return _validate_series(value, "active_schedule_fraction", 0.0, 1.0)

    @field_validator("temp_sensitivity_multiplier_series")
    @classmethod
    def check_temp_multiplier_series(
        cls, value: tuple[float, ...] | None
    ) -> tuple[float, ...] | None:
        if value is None:
            return None
        return _validate_series(value, "temp_sensitivity_multiplier_series", 0.0, 5.0)

    @model_validator(mode="after")
    def check_load_consistency(self) -> Self:
        if self.category != AssetType.LOAD:
            raise ValueError(
                f"Load '{self.load_id}': category must be LOAD, got {self.category}."
            )
        if self.priority_rank != self.criticality.priority_rank:
            raise ValueError(
                f"Load '{self.load_id}': priority_rank ({self.priority_rank}) does not match "
                f"criticality '{self.criticality.value}' (expected {self.criticality.priority_rank})."
            )
        if self.base_load_kw > self.rated_peak_kw:
            raise ValueError(
                f"Load '{self.load_id}': base_load_kw ({self.base_load_kw}) cannot exceed "
                f"rated_peak_kw ({self.rated_peak_kw})."
            )
        if self.criticality == LoadCriticality.CRITICAL and self.sheddable:
            raise ValueError(
                f"Load '{self.load_id}': CRITICAL loads must set sheddable=False. "
                "Unavoidable shortfalls are reported explicitly rather than silently shed."
            )
        return self


class GeneratorAsset(BaseModel):
    """Primary diesel/biofuel festival generator connected to the aggregated bus."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str = Field(min_length=1)
    category: AssetType = Field(default=AssetType.GENERATOR)
    name: str = Field(min_length=1)
    rated_power_kw: float = Field(gt=0.0)
    min_stable_load_kw: float = Field(ge=0.0)
    fuel_rate_l_per_kwh: float = Field(gt=0.0, description="Incremental fuel use proxy (L/kWh).")
    no_load_fuel_l_per_hr: float = Field(ge=0.0, description="Spinning no-load fuel use (L/h).")
    startup_delay_steps: int = Field(ge=0, le=16, description="Restart delay in 15-min steps.")
    availability_mask: tuple[float, ...] = Field(
        description="Available capacity fraction [0.0, 1.0] per interval (1.0=full, 0.0=outage)."
    )

    @field_validator("availability_mask")
    @classmethod
    def check_availability(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        return _validate_series(value, "availability_mask", 0.0, 1.0)

    @model_validator(mode="after")
    def check_limits(self) -> Self:
        if self.category != AssetType.GENERATOR:
            raise ValueError(
                f"Generator '{self.asset_id}': category must be GENERATOR, got {self.category}."
            )
        if self.min_stable_load_kw > self.rated_power_kw:
            raise ValueError(
                f"Generator '{self.asset_id}': min_stable_load_kw ({self.min_stable_load_kw}) "
                f"cannot exceed rated_power_kw ({self.rated_power_kw})."
            )
        return self


class SolarPVAsset(BaseModel):
    """Temporary solar PV installation with inverter cap and temperature derating."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str = Field(min_length=1)
    category: AssetType = Field(default=AssetType.SOLAR_PV)
    name: str = Field(min_length=1)
    nameplate_kwp: float = Field(gt=0.0, description="DC nameplate capacity in kWp at STC.")
    inverter_max_kw: float = Field(gt=0.0, description="AC inverter clipping limit in kW.")
    temp_derating_per_c: float = Field(
        ge=0.0,
        le=0.02,
        description="Fractional power change per deg C away from stc_temp_c (e.g. 0.004).",
    )
    stc_temp_c: float = Field(default=25.0)
    system_loss_factor: float = Field(
        gt=0.0,
        le=1.0,
        description="Combined wiring/soiling/mismatch efficiency factor (0 < f <= 1).",
    )
    curtailment_allowed: bool = Field(default=True)
    availability_mask: tuple[float, ...] = Field(
        description="Available solar array fraction [0.0, 1.0] per interval."
    )

    @field_validator("availability_mask")
    @classmethod
    def check_availability(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        return _validate_series(value, "availability_mask", 0.0, 1.0)

    @model_validator(mode="after")
    def check_solar_category(self) -> Self:
        if self.category != AssetType.SOLAR_PV:
            raise ValueError(
                f"Solar PV '{self.asset_id}': category must be SOLAR_PV, got {self.category}."
            )
        return self


class BatteryAsset(BaseModel):
    """Battery energy-storage system (BESS) with SOC bounds and directional efficiencies."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str = Field(min_length=1)
    category: AssetType = Field(default=AssetType.BATTERY)
    name: str = Field(min_length=1)
    usable_capacity_kwh: float = Field(gt=0.0, description="Usable energy capacity in kWh.")
    max_charge_kw: float = Field(gt=0.0, description="Maximum AC charging power in kW.")
    max_discharge_kw: float = Field(gt=0.0, description="Maximum AC discharging power in kW.")
    charge_efficiency: float = Field(gt=0.0, le=1.0, description="Charging efficiency (0, 1].")
    discharge_efficiency: float = Field(
        gt=0.0, le=1.0, description="Discharging efficiency (0, 1]."
    )
    soc_min_fraction: float = Field(ge=0.0, lt=1.0)
    soc_max_fraction: float = Field(gt=0.0, le=1.0)
    soc_init_fraction: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def check_soc_bounds(self) -> Self:
        if self.category != AssetType.BATTERY:
            raise ValueError(
                f"Battery '{self.asset_id}': category must be BATTERY, got {self.category}."
            )
        if self.soc_min_fraction >= self.soc_max_fraction:
            raise ValueError(
                f"Battery '{self.asset_id}': soc_min_fraction ({self.soc_min_fraction}) "
                f"must be strictly less than soc_max_fraction ({self.soc_max_fraction})."
            )
        if not (self.soc_min_fraction <= self.soc_init_fraction <= self.soc_max_fraction):
            raise ValueError(
                f"Battery '{self.asset_id}': soc_init_fraction ({self.soc_init_fraction}) "
                f"must lie within [{self.soc_min_fraction}, {self.soc_max_fraction}]."
            )
        return self

    @property
    def round_trip_efficiency(self) -> float:
        """Combined AC-to-AC round-trip efficiency."""
        return self.charge_efficiency * self.discharge_efficiency

    @property
    def reserve_energy_above_min_kwh(self) -> float:
        """Initial stored energy available above the minimum SOC floor."""
        return (self.soc_init_fraction - self.soc_min_fraction) * self.usable_capacity_kwh


class DistributionBus(BaseModel):
    """Single aggregated active-power distribution bus linking assets and loads."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str = Field(min_length=1)
    category: AssetType = Field(default=AssetType.BUS)
    name: str = Field(min_length=1)
    max_throughput_kw: float = Field(gt=0.0, description="Bus thermal throughput limit in kW.")
    nominal_voltage_v: float = Field(
        default=400.0,
        gt=0.0,
        description="Reference voltage metadata for display only (single-bus active-power model).",
    )

    @model_validator(mode="after")
    def check_bus_category(self) -> Self:
        if self.category != AssetType.BUS:
            raise ValueError(
                f"Bus '{self.asset_id}': category must be BUS, got {self.category}."
            )
        return self


class AssetRelationship(BaseModel):
    """Directed topological link connecting microgrid assets, zones, and loads."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    relationship_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    target_id: str = Field(min_length=1)
    relationship_type: RelationshipType
    description: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_no_self_loop(self) -> Self:
        if self.source_id == self.target_id:
            raise ValueError(
                f"Relationship '{self.relationship_id}': source_id and target_id cannot be "
                f"identical ('{self.source_id}')."
            )
        return self


class FestivalConfig(BaseModel):
    """Complete immutable configuration for a 24-hour, 96-step festival microgrid simulation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    festival_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    location_label: str = Field(min_length=1)
    dt_hours: float = Field(default=DT_HOURS, gt=0.0)
    steps: int = Field(default=STEPS_PER_DAY)
    zones: tuple[Zone, ...]
    loads: tuple[ElectricalLoad, ...]
    generator: GeneratorAsset
    solar_pv: SolarPVAsset
    battery: BatteryAsset
    bus: DistributionBus
    asset_relationships: tuple[AssetRelationship, ...]
    weather: WeatherProfile
    occupancy: OccupancyProfile
    provenance: ProvenanceMeta

    @model_validator(mode="after")
    def check_festival_integrity(self) -> Self:
        if self.steps != STEPS_PER_DAY:
            raise ValueError(f"steps must equal {STEPS_PER_DAY}, got {self.steps}.")
        if abs(self.dt_hours - DT_HOURS) > 1e-9:
            raise ValueError(
                f"dt_hours must equal {DT_HOURS} (15-min interval), got {self.dt_hours}."
            )
        if len(self.zones) != EXPECTED_ZONE_COUNT:
            raise ValueError(
                f"FestivalConfig must define exactly {EXPECTED_ZONE_COUNT} zones, "
                f"got {len(self.zones)}."
            )
        zone_ids = [z.zone_id for z in self.zones]
        if len(set(zone_ids)) != len(zone_ids):
            raise ValueError("Duplicate zone_id entries detected in zones.")

        zone_codes = [z.code for z in self.zones]
        if len(set(zone_codes)) != len(zone_codes):
            raise ValueError("Duplicate zone codes detected in zones.")

        if len(self.loads) != EXPECTED_LOAD_COUNT:
            raise ValueError(
                f"FestivalConfig must define exactly {EXPECTED_LOAD_COUNT} loads, "
                f"got {len(self.loads)}."
            )
        load_ids = [ld.load_id for ld in self.loads]
        if len(set(load_ids)) != len(load_ids):
            raise ValueError("Duplicate load_id entries detected in loads.")

        # Global unique asset ID check across generator, solar PV, battery, bus, and all loads
        all_asset_ids = [
            self.generator.asset_id,
            self.solar_pv.asset_id,
            self.battery.asset_id,
            self.bus.asset_id,
            *load_ids,
        ]
        if len(set(all_asset_ids)) != len(all_asset_ids):
            seen: set[str] = set()
            duplicates: list[str] = []
            for aid in all_asset_ids:
                if aid in seen:
                    duplicates.append(aid)
                seen.add(aid)
            raise ValueError(f"Duplicate asset IDs detected across festival: {duplicates}.")

        valid_zone_set = set(zone_ids)
        for ld in self.loads:
            if ld.zone_id not in valid_zone_set:
                raise ValueError(f"Load '{ld.load_id}' references unknown zone '{ld.zone_id}'.")

        # Validate directed asset_relationships graph integrity
        rel_ids = [r.relationship_id for r in self.asset_relationships]
        if len(set(rel_ids)) != len(rel_ids):
            raise ValueError("Duplicate relationship_id entries detected in asset_relationships.")

        valid_nodes = set(all_asset_ids) | {z.value for z in zone_ids}
        for rel in self.asset_relationships:
            if rel.source_id not in valid_nodes:
                raise ValueError(
                    f"Relationship '{rel.relationship_id}' references unknown source_id "
                    f"'{rel.source_id}'."
                )
            if rel.target_id not in valid_nodes:
                raise ValueError(
                    f"Relationship '{rel.relationship_id}' references unknown target_id "
                    f"'{rel.target_id}'."
                )

        # Verify generator, solar PV, and battery connect to the aggregated bus
        bus_id = self.bus.asset_id
        connected_to_bus = {
            (r.source_id, r.target_id) for r in self.asset_relationships
        }
        for supply_id in (self.generator.asset_id, self.solar_pv.asset_id, self.battery.asset_id):
            if (supply_id, bus_id) not in connected_to_bus:
                raise ValueError(
                    f"Asset '{supply_id}' must have a relationship targeting bus '{bus_id}'."
                )

        # Verify every zone is fed by the bus and every load is hosted by its declared zone
        for zid in zone_ids:
            if (bus_id, zid.value) not in connected_to_bus:
                raise ValueError(
                    f"Zone '{zid.value}' must be connected from bus '{bus_id}'."
                )
        for ld in self.loads:
            if (ld.zone_id.value, ld.load_id) not in connected_to_bus:
                raise ValueError(
                    f"Load '{ld.load_id}' must have a relationship from zone '{ld.zone_id.value}'."
                )

        return self

    @property
    def total_rated_load_kw(self) -> float:
        """Sum of nameplate peak demands across all 12 loads (non-coincident)."""
        return sum(ld.rated_peak_kw for ld in self.loads)

    @property
    def critical_rated_load_kw(self) -> float:
        """Sum of nameplate peak demands for CRITICAL loads."""
        return sum(
            ld.rated_peak_kw for ld in self.loads if ld.criticality == LoadCriticality.CRITICAL
        )

    def loads_by_zone(self, zone_id: ZoneId) -> tuple[ElectricalLoad, ...]:
        """Return all electrical loads belonging to the given zone."""
        return tuple(ld for ld in self.loads if ld.zone_id == zone_id)

    def with_input_hash(self) -> "FestivalConfig":
        """Return a copy carrying a canonical SHA-256 hash of the configuration."""
        digest = compute_deterministic_hash(
            self.model_copy(
                update={
                    "provenance": self.provenance.model_copy(update={"input_hash": None})
                }
            )
        )
        return self.model_copy(
            update={"provenance": self.provenance.model_copy(update={"input_hash": digest})}
        )
