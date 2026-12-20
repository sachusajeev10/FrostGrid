"""Authoritative synthetic baseline configuration for the FrostGrid Christmas market.

All numerical values in this file are SYNTHETIC ASSUMPTIONS created for a
decision-support simulation prototype. They represent a plausible mid-sized
temporary winter festival (approx. 1,500-2,500 peak visitors) operating on a
typical crisp December day in a temperate northern climate.

See docs/assumptions.md for the engineering rationale behind every parameter.
"""

import math

from frostgrid.core.constants import DT_HOURS, STEPS_PER_DAY
from frostgrid.core.enums import (
    AssetType,
    DataProvenance,
    LoadCriticality,
    RelationshipType,
    ZoneId,
)
from frostgrid.schemas.common import ProvenanceMeta
from frostgrid.schemas.festival import (
    AssetRelationship,
    BatteryAsset,
    DistributionBus,
    ElectricalLoad,
    FestivalConfig,
    GeneratorAsset,
    SolarPVAsset,
    Zone,
)
from frostgrid.schemas.weather import OccupancyProfile, WeatherProfile


def _hour_of_step(step: int) -> float:
    return step * DT_HOURS


def _constant_schedule(value: float) -> tuple[float, ...]:
    return tuple(float(value) for _ in range(STEPS_PER_DAY))


def _window_schedule(
    active_value: float,
    start_hour: float,
    end_hour: float,
    ramp_hours: float = 0.5,
    idle_value: float = 0.0,
) -> tuple[float, ...]:
    """Build a deterministic smooth trapezoidal operating schedule over 24 hours."""
    schedule: list[float] = []
    for step in range(STEPS_PER_DAY):
        h = _hour_of_step(step)
        if h < start_hour - ramp_hours or h > end_hour + ramp_hours:
            frac = idle_value
        elif h < start_hour:
            alpha = (h - (start_hour - ramp_hours)) / ramp_hours if ramp_hours > 0 else 1.0
            frac = idle_value + alpha * (active_value - idle_value)
        elif h > end_hour:
            alpha = ((end_hour + ramp_hours) - h) / ramp_hours if ramp_hours > 0 else 1.0
            frac = idle_value + alpha * (active_value - idle_value)
        else:
            frac = active_value
        schedule.append(round(max(0.0, min(1.0, frac)), 4))
    return tuple(schedule)


def _stage_show_schedule() -> tuple[float, ...]:
    """Two scheduled entertainment blocks: afternoon family set and evening main set."""
    schedule: list[float] = []
    for step in range(STEPS_PER_DAY):
        h = _hour_of_step(step)
        if 14.0 <= h < 16.0:
            frac = 0.65
        elif 17.5 <= h < 21.5:
            frac = 1.0
        elif 13.0 <= h < 14.0 or 16.0 <= h < 17.5:
            frac = 0.25  # Soundcheck / intermission standby
        elif 21.5 <= h < 22.5:
            frac = 0.20  # Teardown
        else:
            frac = 0.0
        schedule.append(frac)
    return tuple(schedule)


def _build_synthetic_weather() -> WeatherProfile:
    """Typical winter day: -2.0 deg C overnight cold to +3.5 deg C early afternoon."""
    temps: list[float] = []
    irradiance: list[float] = []
    cloud: list[float] = []

    for step in range(STEPS_PER_DAY):
        h = _hour_of_step(step)

        # Smooth diurnal temperature curve peaking near 14:00, coldest near 05:00
        temp = 0.75 + 2.75 * math.sin(2.0 * math.pi * (h - 8.5) / 24.0)
        temps.append(round(temp, 2))

        # Short winter daylight window (~08:15 to 16:15), peak ~380 W/m^2 at 12:15
        if 8.25 <= h <= 16.25:
            solar_phase = math.sin(math.pi * (h - 8.25) / 8.0)
            irr = 380.0 * (solar_phase**1.35)
        else:
            irr = 0.0
        irradiance.append(round(irr, 2))

        # Light winter cloud deck thickening slightly in the afternoon
        cld = 0.28 + 0.14 * math.sin(2.0 * math.pi * (h - 11.0) / 24.0)
        cloud.append(round(max(0.0, min(1.0, cld)), 3))

    return WeatherProfile(
        ambient_temp_c=tuple(temps),
        irradiance_wm2=tuple(irradiance),
        cloud_cover_fraction=tuple(cloud),
        provenance=ProvenanceMeta(
            classification=DataProvenance.SYNTHETIC_ASSUMPTION,
            is_synthetic=True,
            source_note="Synthetic baseline winter diurnal curve (temperate northern December day).",
        ),
    )


def _build_synthetic_occupancy() -> OccupancyProfile:
    """Synthetic visitor attendance curve with evening Christmas market peak."""
    occ: list[float] = []
    phases: list[str] = []

    for step in range(STEPS_PER_DAY):
        h = _hour_of_step(step)
        if h < 8.0:
            val, phase = 0.0, "overnight"
        elif h < 10.0:
            val, phase = 0.08, "setup"
        elif h < 12.0:
            val = 0.20 + 0.20 * ((h - 10.0) / 2.0)
            phase = "opening"
        elif h < 16.0:
            val = 0.45 + 0.20 * ((h - 12.0) / 4.0)
            phase = "daytime"
        elif h < 18.0:
            val = 0.65 + 0.30 * ((h - 16.0) / 2.0)
            phase = "dusk_build"
        elif h < 21.0:
            val = 0.95 + 0.05 * math.sin(math.pi * (h - 18.0) / 3.0)
            phase = "peak"
        elif h < 22.5:
            val = 0.95 * (1.0 - (h - 21.0) / 1.5)
            phase = "closing"
        else:
            val, phase = 0.0, "overnight"
        occ.append(round(max(0.0, min(1.0, val)), 3))
        phases.append(phase)

    return OccupancyProfile(
        occupancy_fraction=tuple(occ),
        event_phase_labels=tuple(phases),
        provenance=ProvenanceMeta(
            classification=DataProvenance.SYNTHETIC_ASSUMPTION,
            is_synthetic=True,
            source_note="Synthetic visitor attendance profile for a typical winter market day.",
        ),
    )


def _build_zones() -> tuple[Zone, ...]:
    return (
        Zone(
            zone_id=ZoneId.A_HEATED_TENTS,
            code="A",
            name="Heated Visitor Tents",
            description="Insulated timber-and-canvas warming shelters with electric space heaters.",
            target_priority_note="Partial setback permitted during shortages; avoid full freeze.",
        ),
        Zone(
            zone_id=ZoneId.B_FOOD_BEVERAGE,
            code="B",
            name="Food and Beverage Stalls",
            description="Cold storage, mulled wine urns, electric griddles, and stall POS power.",
            target_priority_note="Refrigeration is CRITICAL for food safety; cooking is ESSENTIAL.",
        ),
        Zone(
            zone_id=ZoneId.C_DECORATIVE_LIGHTING,
            code="C",
            name="Decorative Lighting",
            description="Market tree LEDs, festoon strings, archways, and festive façade glow.",
            target_priority_note="First discretionary tier to shed during generation deficit.",
        ),
        Zone(
            zone_id=ZoneId.D_ENTERTAINMENT_STAGE,
            code="D",
            name="Entertainment Stage",
            description="Main PA sound system, stage wash lighting, and backstage comfort heat.",
            target_priority_note="Flexible/discretionary; can curtail during crisis without safety risk.",
        ),
        Zone(
            zone_id=ZoneId.E_ADMIN_SAFETY,
            code="E",
            name="Administration and Safety",
            description="Emergency lighting, exit signage, first-aid cabin, CCTV, and radio comms.",
            target_priority_note="CRITICAL — protected at all times wherever physically feasible.",
        ),
    )


def _build_loads() -> tuple[ElectricalLoad, ...]:
    market_hours = _window_schedule(1.0, start_hour=10.0, end_hour=21.75, ramp_hours=0.75)
    dusk_lighting = _window_schedule(1.0, start_hour=16.0, end_hour=22.25, ramp_hours=0.5)
    stage_schedule = _stage_show_schedule()
    always_on = _constant_schedule(1.0)

    return (
        # Zone A: Heated Visitor Tents (2 loads)
        ElectricalLoad(
            load_id="L01_TENT_SPACE_HEATING",
            category=AssetType.LOAD,
            name="Main Tent Electric Heaters",
            zone_id=ZoneId.A_HEATED_TENTS,
            criticality=LoadCriticality.ESSENTIAL,
            priority_rank=LoadCriticality.ESSENTIAL.priority_rank,
            rated_peak_kw=45.0,
            base_load_kw=4.0,
            temp_sensitivity_kw_per_c=1.8,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.25,
            operating_hours_label="09:30-22:00 full, overnight frost-protection idle",
            active_schedule_fraction=_window_schedule(
                1.0, start_hour=9.5, end_hour=22.0, ramp_hours=0.75, idle_value=0.15
            ),
            sheddable=True,
            min_restore_fraction=0.5,
            description="Thermostatically controlled warming tent heaters (frost protection overnight).",
        ),
        ElectricalLoad(
            load_id="L02_TENT_CIRCULATION_LIGHT",
            category=AssetType.LOAD,
            name="Tent Ventilation & Ambient Lighting",
            zone_id=ZoneId.A_HEATED_TENTS,
            criticality=LoadCriticality.FLEXIBLE,
            priority_rank=LoadCriticality.FLEXIBLE.priority_rank,
            rated_peak_kw=6.0,
            base_load_kw=1.0,
            temp_sensitivity_kw_per_c=0.0,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.40,
            operating_hours_label="10:00-21:45 (with 45-min ramps)",
            active_schedule_fraction=market_hours,
            sheddable=True,
            min_restore_fraction=0.75,
            description="Air circulation fans and interior warm task lighting for visitor tents.",
        ),
        # Zone B: Food & Beverage Stalls (3 loads)
        ElectricalLoad(
            load_id="L03_FOOD_COLD_CHAIN",
            category=AssetType.LOAD,
            name="Cold Storage & Refrigeration",
            zone_id=ZoneId.B_FOOD_BEVERAGE,
            criticality=LoadCriticality.CRITICAL,
            priority_rank=LoadCriticality.CRITICAL.priority_rank,
            rated_peak_kw=10.0,
            base_load_kw=6.0,
            temp_sensitivity_kw_per_c=0.0,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.35,
            operating_hours_label="00:00-24:00 continuous",
            active_schedule_fraction=always_on,
            sheddable=False,
            min_restore_fraction=1.0,
            description="24/7 perishable food refrigeration and beverage chillers (food safety).",
        ),
        ElectricalLoad(
            load_id="L04_FOOD_COOKING_HOT_DRINKS",
            category=AssetType.LOAD,
            name="Mulled Wine & Electric Cooking",
            zone_id=ZoneId.B_FOOD_BEVERAGE,
            criticality=LoadCriticality.ESSENTIAL,
            priority_rank=LoadCriticality.ESSENTIAL.priority_rank,
            rated_peak_kw=32.0,
            base_load_kw=1.0,
            temp_sensitivity_kw_per_c=0.4,
            temp_reference_c=8.0,
            occupancy_sensitivity_fraction=0.75,
            operating_hours_label="10:00-21:45 (with 45-min ramps)",
            active_schedule_fraction=market_hours,
            sheddable=True,
            min_restore_fraction=0.5,
            description="Electric griddles, soup kettles, and hot beverage urns across food stalls.",
        ),
        ElectricalLoad(
            load_id="L05_FOOD_POS_UTILITY",
            category=AssetType.LOAD,
            name="Stall POS & Service Lighting",
            zone_id=ZoneId.B_FOOD_BEVERAGE,
            criticality=LoadCriticality.FLEXIBLE,
            priority_rank=LoadCriticality.FLEXIBLE.priority_rank,
            rated_peak_kw=4.0,
            base_load_kw=0.5,
            temp_sensitivity_kw_per_c=0.0,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.25,
            operating_hours_label="10:00-21:45 (with 45-min ramps)",
            active_schedule_fraction=market_hours,
            sheddable=True,
            min_restore_fraction=1.0,
            description="Payment terminals, vendor work lights, and small utility sockets.",
        ),
        # Zone C: Decorative Lighting (2 loads)
        ElectricalLoad(
            load_id="L06_TREE_DECOR_LIGHTS",
            category=AssetType.LOAD,
            name="Market Tree & Festoon LEDs",
            zone_id=ZoneId.C_DECORATIVE_LIGHTING,
            criticality=LoadCriticality.DISCRETIONARY,
            priority_rank=LoadCriticality.DISCRETIONARY.priority_rank,
            rated_peak_kw=14.0,
            base_load_kw=0.0,
            temp_sensitivity_kw_per_c=0.0,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.0,
            operating_hours_label="16:00-22:15 (dusk to closing)",
            active_schedule_fraction=dusk_lighting,
            sheddable=True,
            min_restore_fraction=0.5,
            description="Central Christmas tree display and overhead festive LED canopy.",
        ),
        ElectricalLoad(
            load_id="L07_PATHWAY_FEATURE_LIGHTS",
            category=AssetType.LOAD,
            name="Decorative Archways & Façade Glow",
            zone_id=ZoneId.C_DECORATIVE_LIGHTING,
            criticality=LoadCriticality.DISCRETIONARY,
            priority_rank=LoadCriticality.DISCRETIONARY.priority_rank,
            rated_peak_kw=8.0,
            base_load_kw=0.0,
            temp_sensitivity_kw_per_c=0.0,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.0,
            operating_hours_label="16:00-22:15 (dusk to closing)",
            active_schedule_fraction=dusk_lighting,
            sheddable=True,
            min_restore_fraction=0.5,
            description="Non-emergency ornamental light arches and booth façade washes.",
        ),
        # Zone D: Entertainment Stage (3 loads)
        ElectricalLoad(
            load_id="L08_STAGE_AUDIO_VISUAL",
            category=AssetType.LOAD,
            name="PA Sound System & Stage Audio",
            zone_id=ZoneId.D_ENTERTAINMENT_STAGE,
            criticality=LoadCriticality.FLEXIBLE,
            priority_rank=LoadCriticality.FLEXIBLE.priority_rank,
            rated_peak_kw=16.0,
            base_load_kw=0.0,
            temp_sensitivity_kw_per_c=0.0,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.30,
            operating_hours_label="14:00-16:00 afternoon & 17:30-21:30 evening shows",
            active_schedule_fraction=stage_schedule,
            sheddable=True,
            min_restore_fraction=1.0,
            description="Main public address audio rack, monitors, and mixing console.",
        ),
        ElectricalLoad(
            load_id="L09_STAGE_EFFECT_LIGHTING",
            category=AssetType.LOAD,
            name="Stage Wash & Effect Lighting",
            zone_id=ZoneId.D_ENTERTAINMENT_STAGE,
            criticality=LoadCriticality.DISCRETIONARY,
            priority_rank=LoadCriticality.DISCRETIONARY.priority_rank,
            rated_peak_kw=12.0,
            base_load_kw=0.0,
            temp_sensitivity_kw_per_c=0.0,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.10,
            operating_hours_label="14:00-16:00 afternoon & 17:30-21:30 evening shows",
            active_schedule_fraction=stage_schedule,
            sheddable=True,
            min_restore_fraction=0.5,
            description="Theatrical moving heads, truss fixtures, and stage backdrop LEDs.",
        ),
        ElectricalLoad(
            load_id="L10_STAGE_BACKSTAGE_HEAT",
            category=AssetType.LOAD,
            name="Performer Backstage Comfort Heat",
            zone_id=ZoneId.D_ENTERTAINMENT_STAGE,
            criticality=LoadCriticality.FLEXIBLE,
            priority_rank=LoadCriticality.FLEXIBLE.priority_rank,
            rated_peak_kw=8.0,
            base_load_kw=0.5,
            temp_sensitivity_kw_per_c=0.35,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.10,
            operating_hours_label="12:30-22:00 rehearsals and shows",
            active_schedule_fraction=_window_schedule(
                1.0, start_hour=12.5, end_hour=22.0, ramp_hours=0.5
            ),
            sheddable=True,
            min_restore_fraction=0.5,
            description="Small green-room heaters active during rehearsals and performances.",
        ),
        # Zone E: Administration & Safety (2 loads)
        ElectricalLoad(
            load_id="L11_EMERGENCY_LIGHTING_EXITS",
            category=AssetType.LOAD,
            name="Emergency Lighting, Exits & First Aid",
            zone_id=ZoneId.E_ADMIN_SAFETY,
            criticality=LoadCriticality.CRITICAL,
            priority_rank=LoadCriticality.CRITICAL.priority_rank,
            rated_peak_kw=8.0,
            base_load_kw=5.0,
            temp_sensitivity_kw_per_c=0.12,
            temp_reference_c=8.0,
            occupancy_sensitivity_fraction=0.20,
            operating_hours_label="00:00-24:00 continuous",
            active_schedule_fraction=always_on,
            sheddable=False,
            min_restore_fraction=1.0,
            description="Illuminated exit routes, pathway safety lights, and first-aid cabin heat.",
        ),
        ElectricalLoad(
            load_id="L12_COMMS_SECURITY_OPS",
            category=AssetType.LOAD,
            name="Control Cabin, CCTV & Radio Comms",
            zone_id=ZoneId.E_ADMIN_SAFETY,
            criticality=LoadCriticality.CRITICAL,
            priority_rank=LoadCriticality.CRITICAL.priority_rank,
            rated_peak_kw=7.0,
            base_load_kw=4.0,
            temp_sensitivity_kw_per_c=0.05,
            temp_reference_c=10.0,
            occupancy_sensitivity_fraction=0.15,
            operating_hours_label="00:00-24:00 continuous",
            active_schedule_fraction=always_on,
            sheddable=False,
            min_restore_fraction=1.0,
            description="Festival operations desk, security cameras, radio chargers, and network gear.",
        ),
    )


def _build_asset_relationships(
    zones: tuple[Zone, ...],
    loads: tuple[ElectricalLoad, ...],
    generator_id: str,
    solar_id: str,
    battery_id: str,
    bus_id: str,
) -> tuple[AssetRelationship, ...]:
    """Construct the directed graph connecting supply assets, bus, zones, and loads."""
    relationships: list[AssetRelationship] = [
        AssetRelationship(
            relationship_id="REL_GEN_TO_BUS",
            source_id=generator_id,
            target_id=bus_id,
            relationship_type=RelationshipType.SUPPLIES,
            description="Primary generator feeds active power into the aggregated bus.",
        ),
        AssetRelationship(
            relationship_id="REL_PV_TO_BUS",
            source_id=solar_id,
            target_id=bus_id,
            relationship_type=RelationshipType.SUPPLIES,
            description="Solar PV array feeds AC inverter output into the aggregated bus.",
        ),
        AssetRelationship(
            relationship_id="REL_BESS_TO_BUS",
            source_id=battery_id,
            target_id=bus_id,
            relationship_type=RelationshipType.BIDIRECTIONAL_STORAGE,
            description="Battery container charges from and discharges to the aggregated bus.",
        ),
    ]
    for zone in zones:
        relationships.append(
            AssetRelationship(
                relationship_id=f"REL_BUS_TO_{zone.code}",
                source_id=bus_id,
                target_id=zone.zone_id.value,
                relationship_type=RelationshipType.FEEDS_ZONE,
                description=f"Aggregated bus distributes power to Zone {zone.code} ({zone.name}).",
            )
        )
    for load in loads:
        relationships.append(
            AssetRelationship(
                relationship_id=f"REL_{load.zone_id.value}_TO_{load.load_id}",
                source_id=load.zone_id.value,
                target_id=load.load_id,
                relationship_type=RelationshipType.HOSTS_LOAD,
                description=f"Zone hosts electrical load '{load.name}'.",
            )
        )
    return tuple(relationships)


def build_default_festival_config() -> FestivalConfig:
    """Return a validated, hashed, immutable baseline synthetic Christmas market config."""
    full_availability = _constant_schedule(1.0)
    zones = _build_zones()
    loads = _build_loads()
    generator = GeneratorAsset(
        asset_id="GEN_PRIMARY_01",
        category=AssetType.GENERATOR,
        name="Primary HVO/Diesel Event Generator",
        rated_power_kw=150.0,
        min_stable_load_kw=25.0,
        fuel_rate_l_per_kwh=0.28,
        no_load_fuel_l_per_hr=3.0,
        startup_delay_steps=1,
        availability_mask=full_availability,
    )
    solar_pv = SolarPVAsset(
        asset_id="PV_CANOPY_01",
        category=AssetType.SOLAR_PV,
        name="Temporary Canopy Solar PV Array",
        nameplate_kwp=45.0,
        inverter_max_kw=40.0,
        temp_derating_per_c=0.004,
        stc_temp_c=25.0,
        system_loss_factor=0.85,
        curtailment_allowed=True,
        availability_mask=full_availability,
    )
    battery = BatteryAsset(
        asset_id="BESS_MAIN_01",
        category=AssetType.BATTERY,
        name="Mobile LiFePO4 Battery Container",
        usable_capacity_kwh=240.0,
        max_charge_kw=60.0,
        max_discharge_kw=60.0,
        charge_efficiency=0.94,
        discharge_efficiency=0.94,
        soc_min_fraction=0.15,
        soc_max_fraction=0.95,
        soc_init_fraction=0.65,
    )
    bus = DistributionBus(
        asset_id="BUS_MAIN_01",
        category=AssetType.BUS,
        name="Aggregated Festival Distribution Bus",
        max_throughput_kw=200.0,
        nominal_voltage_v=400.0,
    )

    config = FestivalConfig(
        festival_id="FROSTGRID_DEMO_XMAS_MARKET_01",
        name="Northgate Winter Festival & Christmas Market (Synthetic)",
        location_label="Hypothetical Northern Temperate City",
        dt_hours=DT_HOURS,
        steps=STEPS_PER_DAY,
        zones=zones,
        loads=loads,
        generator=generator,
        solar_pv=solar_pv,
        battery=battery,
        bus=bus,
        asset_relationships=_build_asset_relationships(
            zones=zones,
            loads=loads,
            generator_id=generator.asset_id,
            solar_id=solar_pv.asset_id,
            battery_id=battery.asset_id,
            bus_id=bus.asset_id,
        ),
        weather=_build_synthetic_weather(),
        occupancy=_build_synthetic_occupancy(),
        provenance=ProvenanceMeta(
            classification=DataProvenance.SYNTHETIC_ASSUMPTION,
            is_synthetic=True,
            source_note=(
                "Complete synthetic configuration for FrostGrid prototype development and stress "
                "testing. Not measured from a live festival site."
            ),
        ),
    )
    return config.with_input_hash()
