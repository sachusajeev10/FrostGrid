"""Unit tests for Stage 2: core enums/constants, Pydantic validation, and default config."""

import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from frostgrid.config import (
    DEFAULT_CONFIG_JSON_PATH,
    build_default_festival_config,
    load_festival_config_json,
)
from frostgrid.core.constants import (
    DT_HOURS,
    EXPECTED_LOAD_COUNT,
    EXPECTED_ZONE_COUNT,
    STEPS_PER_DAY,
)
from frostgrid.core.enums import (
    AssetType,
    DataProvenance,
    LoadCriticality,
    RelationshipType,
    ZoneId,
)
from frostgrid.core.errors import ConfigurationError
from frostgrid.schemas.festival import (
    AssetRelationship,
    BatteryAsset,
    ElectricalLoad,
    GeneratorAsset,
    SolarPVAsset,
)


def test_default_festival_structure_and_totals() -> None:
    cfg = build_default_festival_config()

    assert cfg.steps == STEPS_PER_DAY == 96
    assert cfg.dt_hours == DT_HOURS == 0.25
    assert len(cfg.zones) == EXPECTED_ZONE_COUNT == 5
    assert len(cfg.loads) == EXPECTED_LOAD_COUNT == 12
    assert cfg.total_rated_load_kw == pytest.approx(170.0)
    assert cfg.critical_rated_load_kw == pytest.approx(25.0)

    # Every zone has at least one load
    for zone in cfg.zones:
        assert len(cfg.loads_by_zone(zone.zone_id)) >= 1


def test_default_festival_provenance_and_determinism() -> None:
    cfg_a = build_default_festival_config()
    cfg_b = build_default_festival_config()

    assert cfg_a.provenance.classification == DataProvenance.SYNTHETIC_ASSUMPTION
    assert cfg_a.provenance.is_synthetic is True
    assert cfg_a.provenance.input_hash is not None
    assert len(cfg_a.provenance.input_hash) == 64
    assert cfg_a.provenance.input_hash == cfg_b.provenance.input_hash
    assert cfg_a.weather.provenance.is_synthetic is True
    assert cfg_a.occupancy.provenance.is_synthetic is True


def test_config_is_immutable() -> None:
    cfg = build_default_festival_config()
    with pytest.raises(ValidationError):
        cfg.name = "Mutated Festival"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        cfg.battery.soc_init_fraction = 0.20  # type: ignore[misc]


def test_critical_loads_cannot_be_marked_sheddable() -> None:
    schedule = tuple(1.0 for _ in range(STEPS_PER_DAY))
    with pytest.raises(ValidationError, match="sheddable=False"):
        ElectricalLoad(
            load_id="L_BAD_CRIT",
            name="Invalid Critical Load",
            zone_id=ZoneId.E_ADMIN_SAFETY,
            criticality=LoadCriticality.CRITICAL,
            priority_rank=LoadCriticality.CRITICAL.priority_rank,
            rated_peak_kw=10.0,
            base_load_kw=5.0,
            temp_sensitivity_kw_per_c=0.0,
            occupancy_sensitivity_fraction=0.0,
            operating_hours_label="00:00-24:00",
            active_schedule_fraction=schedule,
            sheddable=True,
            description="Should fail validation.",
        )


def test_load_base_cannot_exceed_peak() -> None:
    schedule = tuple(1.0 for _ in range(STEPS_PER_DAY))
    with pytest.raises(ValidationError, match="base_load_kw"):
        ElectricalLoad(
            load_id="L_BAD_BASE",
            name="Invalid Base Load",
            zone_id=ZoneId.A_HEATED_TENTS,
            criticality=LoadCriticality.FLEXIBLE,
            priority_rank=LoadCriticality.FLEXIBLE.priority_rank,
            rated_peak_kw=5.0,
            base_load_kw=8.0,
            temp_sensitivity_kw_per_c=0.0,
            occupancy_sensitivity_fraction=0.0,
            operating_hours_label="00:00-24:00",
            active_schedule_fraction=schedule,
            sheddable=True,
            description="Should fail validation.",
        )


def test_battery_properties_and_soc_validation() -> None:
    cfg = build_default_festival_config()
    assert cfg.battery.round_trip_efficiency == pytest.approx(0.94 * 0.94)
    assert cfg.battery.reserve_energy_above_min_kwh == pytest.approx(120.0)

    with pytest.raises(ValidationError, match="soc_min_fraction"):
        BatteryAsset(
            asset_id="B_BAD",
            name="Bad SOC Order",
            usable_capacity_kwh=100.0,
            max_charge_kw=50.0,
            max_discharge_kw=50.0,
            charge_efficiency=0.95,
            discharge_efficiency=0.95,
            soc_min_fraction=0.80,
            soc_max_fraction=0.50,
            soc_init_fraction=0.60,
        )

    with pytest.raises(ValidationError, match="soc_init_fraction"):
        BatteryAsset(
            asset_id="B_BAD_INIT",
            name="Bad Init SOC",
            usable_capacity_kwh=100.0,
            max_charge_kw=50.0,
            max_discharge_kw=50.0,
            charge_efficiency=0.95,
            discharge_efficiency=0.95,
            soc_min_fraction=0.20,
            soc_max_fraction=0.90,
            soc_init_fraction=0.10,
        )


def test_generator_min_stable_load_and_schedule_length() -> None:
    full_avail = tuple(1.0 for _ in range(STEPS_PER_DAY))
    with pytest.raises(ValidationError, match="min_stable_load_kw"):
        GeneratorAsset(
            asset_id="G_BAD",
            name="Invalid Generator",
            rated_power_kw=100.0,
            min_stable_load_kw=120.0,
            fuel_rate_l_per_kwh=0.28,
            no_load_fuel_l_per_hr=3.0,
            startup_delay_steps=1,
            availability_mask=full_avail,
        )

    with pytest.raises(ValidationError, match="96"):
        GeneratorAsset(
            asset_id="G_SHORT",
            name="Short Schedule Generator",
            rated_power_kw=100.0,
            min_stable_load_kw=20.0,
            fuel_rate_l_per_kwh=0.28,
            no_load_fuel_l_per_hr=3.0,
            startup_delay_steps=1,
            availability_mask=(1.0, 1.0, 1.0),
        )


def test_weather_rejects_nan_and_out_of_bounds() -> None:
    cfg = build_default_festival_config()
    bad_temps = list(cfg.weather.ambient_temp_c)
    bad_temps[10] = math.nan
    with pytest.raises(ValidationError, match="finite"):
        cfg.weather.__class__.model_validate(
            {
                **cfg.weather.model_dump(),
                "ambient_temp_c": tuple(bad_temps),
            }
        )

    bad_irr = list(cfg.weather.irradiance_wm2)
    bad_irr[5] = -10.0
    with pytest.raises(ValidationError, match="outside valid bounds"):
        cfg.weather.__class__.model_validate(
            {
                **cfg.weather.model_dump(),
                "irradiance_wm2": tuple(bad_irr),
            }
        )


def test_festival_config_rejects_wrong_counts_and_duplicates() -> None:
    cfg = build_default_festival_config()
    with pytest.raises(ValidationError, match="exactly 5 zones"):
        cfg.__class__.model_validate({**cfg.model_dump(), "zones": cfg.zones[:-1]})

    dup_loads = list(cfg.loads)
    dup_loads[-1] = dup_loads[0]
    with pytest.raises(ValidationError, match="Duplicate load_id"):
        cfg.__class__.model_validate({**cfg.model_dump(), "loads": tuple(dup_loads)})


def test_extra_fields_forbidden() -> None:
    cfg = build_default_festival_config()
    raw = cfg.model_dump()
    raw["unexpected_key"] = 123
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        cfg.__class__.model_validate(raw)


def test_criticality_weights_strictly_ordered() -> None:
    assert LoadCriticality.CRITICAL.penalty_weight > LoadCriticality.ESSENTIAL.penalty_weight
    assert LoadCriticality.ESSENTIAL.penalty_weight > LoadCriticality.FLEXIBLE.penalty_weight
    assert LoadCriticality.FLEXIBLE.penalty_weight > LoadCriticality.DISCRETIONARY.penalty_weight


def test_load_festival_config_json_matches_default() -> None:
    assert DEFAULT_CONFIG_JSON_PATH.exists()
    from_json = load_festival_config_json(DEFAULT_CONFIG_JSON_PATH)
    from_builder = build_default_festival_config()

    assert from_json.provenance.input_hash == from_builder.provenance.input_hash
    assert len(from_json.asset_relationships) == 20  # 3 supply->bus + 5 bus->zone + 12 zone->load
    assert from_json.generator.category == AssetType.GENERATOR
    assert from_json.solar_pv.category == AssetType.SOLAR_PV
    assert from_json.battery.category == AssetType.BATTERY
    assert from_json.bus.category == AssetType.BUS
    assert all(ld.category == AssetType.LOAD for ld in from_json.loads)


def test_missing_or_corrupt_json_raises_configuration_error(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.json"
    with pytest.raises(ConfigurationError, match="not found"):
        load_festival_config_json(missing)

    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{invalid json", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="parse JSON"):
        load_festival_config_json(corrupt)


def test_priority_rank_must_match_criticality() -> None:
    schedule = tuple(1.0 for _ in range(STEPS_PER_DAY))
    with pytest.raises(ValidationError, match="priority_rank"):
        ElectricalLoad(
            load_id="L_BAD_RANK",
            name="Mismatched Priority Rank",
            zone_id=ZoneId.C_DECORATIVE_LIGHTING,
            criticality=LoadCriticality.FLEXIBLE,
            priority_rank=1,
            rated_peak_kw=5.0,
            base_load_kw=0.0,
            temp_sensitivity_kw_per_c=0.0,
            occupancy_sensitivity_fraction=0.0,
            operating_hours_label="16:00-22:00",
            active_schedule_fraction=schedule,
            sheddable=True,
            description="Should fail because FLEXIBLE rank is 3, not 1.",
        )


def test_global_unique_asset_ids_enforced() -> None:
    cfg = build_default_festival_config()
    colliding_load = cfg.loads[0].model_copy(update={"load_id": cfg.generator.asset_id})
    raw = cfg.model_dump()
    raw["loads"] = (colliding_load.model_dump(), *[ld.model_dump() for ld in cfg.loads[1:]])
    with pytest.raises(ValidationError, match="Duplicate asset IDs"):
        cfg.__class__.model_validate(raw)


def test_solar_and_positive_rating_validations() -> None:
    full_avail = tuple(1.0 for _ in range(STEPS_PER_DAY))
    with pytest.raises(ValidationError):
        SolarPVAsset(
            asset_id="PV_BAD",
            name="Zero Solar",
            nameplate_kwp=0.0,
            inverter_max_kw=10.0,
            temp_derating_per_c=0.004,
            system_loss_factor=0.85,
            availability_mask=full_avail,
        )
    with pytest.raises(ValidationError):
        SolarPVAsset(
            asset_id="PV_BAD_LOSS",
            name="Invalid Loss Factor",
            nameplate_kwp=20.0,
            inverter_max_kw=18.0,
            temp_derating_per_c=0.004,
            system_loss_factor=1.2,
            availability_mask=full_avail,
        )


def test_asset_relationship_integrity_rules() -> None:
    with pytest.raises(ValidationError, match="cannot be identical"):
        AssetRelationship(
            relationship_id="REL_LOOP",
            source_id="BUS_MAIN_01",
            target_id="BUS_MAIN_01",
            relationship_type=RelationshipType.SUPPLIES,
            description="Self-loop must fail.",
        )

    cfg = build_default_festival_config()
    raw_bad_node = cfg.model_dump()
    raw_bad_node["asset_relationships"] = [
        *raw_bad_node["asset_relationships"],
        {
            "relationship_id": "REL_GHOST",
            "source_id": "NONEXISTENT_ASSET",
            "target_id": cfg.bus.asset_id,
            "relationship_type": RelationshipType.SUPPLIES.value,
            "description": "Invalid source node.",
        },
    ]
    with pytest.raises(ValidationError, match="unknown source_id"):
        cfg.__class__.model_validate(raw_bad_node)

    raw_missing_link = cfg.model_dump()
    raw_missing_link["asset_relationships"] = [
        r for r in raw_missing_link["asset_relationships"] if r["relationship_id"] != "REL_PV_TO_BUS"
    ]
    with pytest.raises(ValidationError, match="must have a relationship targeting bus"):
        cfg.__class__.model_validate(raw_missing_link)
