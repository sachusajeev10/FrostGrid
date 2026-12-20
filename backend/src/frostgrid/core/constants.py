"""System-wide physical and horizon constants for FrostGrid.

All internal calculations use consistent SI-derived engineering units:
- Power: kW
- Energy: kWh
- Time interval: hours (DT_HOURS = 0.25 -> 15 minutes)
- Temperature: degrees Celsius
- Solar irradiance: W/m^2
- Fractions (SOC, efficiency, cloud cover, occupancy): dimensionless [0.0, 1.0]
"""

SIMULATION_HOURS: int = 24
DT_MINUTES: int = 15
DT_HOURS: float = DT_MINUTES / 60.0  # 0.25 h per step
STEPS_PER_DAY: int = int(SIMULATION_HOURS / DT_HOURS)  # 96 steps

EXPECTED_ZONE_COUNT: int = 5
EXPECTED_LOAD_COUNT: int = 12

POWER_BALANCE_TOL_KW: float = 1e-6
SOC_TOL: float = 1e-6

SCHEMA_VERSION: str = "1.0.0"

SYNTHETIC_DISCLAIMER: str = (
    "FrostGrid is a decision-support simulation prototype built on synthetic data. "
    "It is not a certified electrical safety system or physical microgrid controller."
)
