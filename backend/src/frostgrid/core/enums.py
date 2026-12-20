"""Typed domain enumerations shared across schemas, models, engine, and API layers."""

from enum import Enum


class ZoneId(str, Enum):
    """The five fixed zones of the hypothetical FrostGrid Christmas market."""

    A_HEATED_TENTS = "A_HEATED_TENTS"
    B_FOOD_BEVERAGE = "B_FOOD_BEVERAGE"
    C_DECORATIVE_LIGHTING = "C_DECORATIVE_LIGHTING"
    D_ENTERTAINMENT_STAGE = "D_ENTERTAINMENT_STAGE"
    E_ADMIN_SAFETY = "E_ADMIN_SAFETY"


class LoadCriticality(str, Enum):
    """Hierarchical criticality tiers for load protection and shedding order."""

    CRITICAL = "CRITICAL"
    ESSENTIAL = "ESSENTIAL"
    FLEXIBLE = "FLEXIBLE"
    DISCRETIONARY = "DISCRETIONARY"

    @property
    def penalty_weight(self) -> float:
        """Relative penalty per kW of unserved load for optimisation and triage.

        Higher weight ensures the solver sheds lower-priority demand first and
        protects critical loads wherever physically feasible.
        """
        weights = {
            LoadCriticality.CRITICAL: 1000.0,
            LoadCriticality.ESSENTIAL: 100.0,
            LoadCriticality.FLEXIBLE: 15.0,
            LoadCriticality.DISCRETIONARY: 1.0,
        }
        return weights[self]

    @property
    def priority_rank(self) -> int:
        """Lower integer means higher restoration and protection priority."""
        ranks = {
            LoadCriticality.CRITICAL: 1,
            LoadCriticality.ESSENTIAL: 2,
            LoadCriticality.FLEXIBLE: 3,
            LoadCriticality.DISCRETIONARY: 4,
        }
        return ranks[self]


class DataProvenance(str, Enum):
    """Explicit classification of data origin to preserve scientific credibility."""

    SYNTHETIC_ASSUMPTION = "SYNTHETIC_ASSUMPTION"
    MODEL_CALCULATION = "MODEL_CALCULATION"
    SIMULATED_RESULT = "SIMULATED_RESULT"
    EXPERIMENTALLY_VALIDATED = "EXPERIMENTALLY_VALIDATED"
    REAL_WORLD_OPERATIONAL = "REAL_WORLD_OPERATIONAL"


class ScenarioType(str, Enum):
    """Supported crisis and stress-testing scenario categories."""

    BASELINE = "BASELINE"
    GENERATOR_OUTAGE = "GENERATOR_OUTAGE"
    GENERATOR_DERATE = "GENERATOR_DERATE"
    COLD_WAVE = "COLD_WAVE"
    LOW_SOLAR = "LOW_SOLAR"
    DEMAND_SPIKE = "DEMAND_SPIKE"
    COMPOUND_CRISIS = "COMPOUND_CRISIS"


class DispatchMode(str, Enum):
    """Microgrid dispatch policy used during a 96-step simulation run."""

    RULE_BASED = "RULE_BASED"
    OPTIMISED_LP = "OPTIMISED_LP"


class AssetType(str, Enum):
    """Asset categories across generation, storage, distribution, and demand."""

    GENERATOR = "GENERATOR"
    SOLAR_PV = "SOLAR_PV"
    BATTERY = "BATTERY"
    BUS = "BUS"
    LOAD = "LOAD"


class RelationshipType(str, Enum):
    """Directed topology links between assets, the distribution bus, zones, and loads."""

    SUPPLIES = "SUPPLIES"
    BIDIRECTIONAL_STORAGE = "BIDIRECTIONAL_STORAGE"
    FEEDS_ZONE = "FEEDS_ZONE"
    HOSTS_LOAD = "HOSTS_LOAD"
