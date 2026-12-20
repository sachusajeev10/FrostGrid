# FrostGrid — Synthetic Assumptions Log

> **Classification:** `SYNTHETIC_ASSUMPTION`  
> Every parameter in `festival_default.py` is synthetic and designed for engineering plausibility in a mid-sized temporary Christmas market (approx. 1,500–2,500 peak visitors). None of these values are measured operational data or experimentally validated site profiles.

## 1. Horizon & Time Resolution
- **Duration:** 24 hours (`00:00` to `23:45` local festival time)
- **Interval:** 15 minutes (`Δt = 0.25 h`)
- **Total steps:** 96
- **Units:** `kW` (active power), `kWh` (energy), `°C` (temperature), `W/m²` (irradiance)

## 2. Festival Zones & 12 Loads (170.0 kW non-coincident nameplate)

| Load ID | Zone | Name | Criticality | Sheddable | Base (kW) | Peak (kW) | Cold Sens. (kW/°C) |
|---|---|---|---|---|---:|---:|---:|
| `L01_TENT_SPACE_HEATING` | A | Main Tent Electric Heaters | ESSENTIAL | Yes | 4.0 | 45.0 | 1.80 |
| `L02_TENT_CIRCULATION_LIGHT` | A | Tent Ventilation & Ambient Lighting | FLEXIBLE | Yes | 1.0 | 6.0 | 0.00 |
| `L03_FOOD_COLD_CHAIN` | B | Cold Storage & Refrigeration | CRITICAL | No | 6.0 | 10.0 | 0.00 |
| `L04_FOOD_COOKING_HOT_DRINKS` | B | Mulled Wine & Electric Cooking | ESSENTIAL | Yes | 1.0 | 32.0 | 0.40 |
| `L05_FOOD_POS_UTILITY` | B | Stall POS & Service Lighting | FLEXIBLE | Yes | 0.5 | 4.0 | 0.00 |
| `L06_TREE_DECOR_LIGHTS` | C | Market Tree & Festoon LEDs | DISCRETIONARY | Yes | 0.0 | 14.0 | 0.00 |
| `L07_PATHWAY_FEATURE_LIGHTS` | C | Decorative Archways & Façade Glow | DISCRETIONARY | Yes | 0.0 | 8.0 | 0.00 |
| `L08_STAGE_AUDIO_VISUAL` | D | PA Sound System & Stage Audio | FLEXIBLE | Yes | 0.0 | 16.0 | 0.00 |
| `L09_STAGE_EFFECT_LIGHTING` | D | Stage Wash & Effect Lighting | DISCRETIONARY | Yes | 0.0 | 12.0 | 0.00 |
| `L10_STAGE_BACKSTAGE_HEAT` | D | Performer Backstage Comfort Heat | FLEXIBLE | Yes | 0.5 | 8.0 | 0.35 |
| `L11_EMERGENCY_LIGHTING_EXITS` | E | Emergency Lighting, Exits & First Aid | CRITICAL | No | 5.0 | 8.0 | 0.12 |
| `L12_COMMS_SECURITY_OPS` | E | Control Cabin, CCTV & Radio Comms | CRITICAL | No | 4.0 | 7.0 | 0.05 |

- **Critical nameplate sum:** `25.0 kW` (always protected wherever physically feasible).

## 3. Generation, Storage & Bus Assets
- **Primary Generator (`GEN_PRIMARY_01`):** `150 kW` rated, `25 kW` min stable load, `0.28 L/kWh` incremental fuel proxy, `3.0 L/h` no-load fuel proxy, 15-minute startup delay.
- **Solar PV (`PV_CANOPY_01`):** `45 kWp` DC nameplate, `40 kW` AC inverter limit, `0.4%/°C` temperature coefficient, `0.85` system loss factor. Short December daylight yields peak ~380 W/m² around 12:15.
- **Battery BESS (`BESS_MAIN_01`):** `240 kWh` usable capacity, `60 kW` max charge/discharge, `94%` charge efficiency, `94%` discharge efficiency (`88.36%` round-trip), SOC operating window `15%–95%`, initial SOC `65%` (`120 kWh` stored above `SOC_min`).
- **Distribution Bus (`BUS_MAIN_01`):** `200 kW` thermal throughput limit, `400 V` reference label (single-bus active-power balance model only; reactive power and voltage drop are not modelled).
